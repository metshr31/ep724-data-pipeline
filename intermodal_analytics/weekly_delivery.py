#!/usr/bin/env python3
"""Independent INI production driver. Durable public-data history and fail-closed SMTP."""
import argparse, hashlib, json, os, shutil, smtplib, ssl, subprocess, sys
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo
from refresh_history import refresh, fetch, convert, load

HERE=Path(__file__).resolve().parent
BRANCH='ini-history'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def write_json(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n',encoding='utf-8'); tmp.replace(p)
def read_json(p): return json.loads(p.read_text(encoding='utf-8'))
def git(state,*args): subprocess.run(['git','-C',str(state),*args],check=True)
def persist(state,message):
    git(state,'add','--','ini_state')
    changed=subprocess.run(['git','-C',str(state),'diff','--cached','--quiet']).returncode
    if changed==0: return
    if changed!=1: raise RuntimeError('Could not inspect staged analytics state')
    git(state,'-c','user.name=INI automation','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com','commit','-m',message)
    git(state,'push','origin','HEAD:refs/heads/'+BRANCH)
def expected_friday(today):
    return today-timedelta(days=(today.weekday()-2)%7+5)
def delivery_status(path):
    if not path.exists(): return None
    status=read_json(path)['status']
    if status not in ('attempting','sent'): raise ValueError('Unknown delivery ledger status')
    return status
def make_message(report,xlsx,sender,recipient):
    d=report['report_date']; msg=EmailMessage()
    msg['From']=sender; msg['To']=recipient
    msg['Subject']=f'INI weekly intermodal intelligence | {d}'
    msg['Message-ID']=f'<ini-{d}@{sender.rsplit("@",1)[-1]}>'
    body=[f'Intermodal Network Intelligence — {d}', 'Six-carrier EP724 report; four-week measures. Research findings require editorial verification.', '']
    for p in report['profiles']:
        v=p['delay_burden_4w']; yoy=p['burden_yoy']
        body.append(p['railroad']+': delay burden '+(f'{v:.2f}' if v is not None else 'unavailable')+'; YoY '+(f'{yoy:+.1%}' if yoy is not None else 'unavailable'))
    body.extend(['',f"{len(report['leads'])} rule-based reporting leads. See attached dashboard and methodology.",'Forecasts and statistical alarms are research-only. Canadian reporting scope remains unverified.'])
    msg.set_content('\n'.join(body))
    msg.add_attachment(xlsx.read_bytes(),maintype='application',subtype='vnd.openxmlformats-officedocument.spreadsheetml.sheet',filename=f'INI_{d}.xlsx')
    return msg
def smtp_send(msg,sender,password,host,port):
    # Avoid logging SMTP exceptions that may contain email addresses.
    try:
        with smtplib.SMTP_SSL(host,port,context=ssl.create_default_context(),timeout=120) as server:
            server.login(sender,password)
            if server.send_message(msg): raise RuntimeError('SMTP recipient refused')
    except Exception as e: raise RuntimeError('SMTP delivery not confirmed: '+type(e).__name__) from None
def deliver(ledger,report,xlsx,save,send):
    if delivery_status(ledger)=='sent': return 'already_sent'
    if delivery_status(ledger)=='attempting': raise RuntimeError('Unresolved prior delivery attempt: verify receipt before manual reconciliation')
    d=report['report_date']; claim={'report_date':d,'status':'attempting','xlsx_sha256':sha(xlsx),'run_id':os.getenv('GITHUB_RUN_ID','local'),'attempted_utc':datetime.now(timezone.utc).isoformat()}
    write_json(ledger,claim); save('Claim INI delivery '+d)
    send()
    write_json(ledger,{**claim,'status':'sent','sent_utc':datetime.now(timezone.utc).isoformat()});save('Confirm INI delivery '+d)
    return 'sent'
def run(a):
    target=a.through or expected_friday(datetime.now(ZoneInfo('America/New_York')).date())
    if target.weekday()!=4 or target>expected_friday(datetime.now(ZoneInfo('America/New_York')).date()): raise ValueError('Expected an already elapsed reporting Friday')
    report_date=target+timedelta(days=5)
    state=a.state.resolve(); root=a.out.resolve(); home=state/'ini_state'
    ledger=home/'delivery'/f'{report_date}.json'
    status=delivery_status(ledger)
    if a.send and status=='sent': print('Report already delivered; skip.');return
    if a.send and status=='attempting': raise RuntimeError('Unresolved delivery attempt; no automatic resend')
    root.mkdir(parents=True,exist_ok=False)
    source=a.master.resolve(); source_hash=sha(source)
    seed=home/'intermodal_history.csv'
    if seed.exists():
        manifest=read_json(home/'history_manifest.json')
        if sha(seed)!=manifest['history_sha256']: raise ValueError('Durable history checksum mismatch')
        _,_,last=load(seed)
        if str(last)!=manifest['latest_report_date']:raise ValueError('Durable history date mismatch')
        # Compare last archived API week to detect revisions to required fields.
        prev=last-timedelta(days=5); raw=home/'raw'/f'portal_{prev}.json'
        if raw.exists() and convert(read_json(raw),prev)!=convert(fetch(prev),prev):
            raise ValueError('Revision to most recent archived API week; manual review required')
    else:
        subprocess.run([sys.executable,str(HERE/'intermodal_analytics.py'),str(source),'--out-dir',str(root/'seed')],check=True)
        seed=root/'seed/intermodal_history.csv'
    m=refresh(seed,root/'history',target)
    if m['latest_report_date']!=str(report_date):raise ValueError('Target date not reached')
    if not m['fetched'] and not (home/'raw'/f'portal_{target}.json').exists():
        raise ValueError('Target already in original seed; choose a later live week for this workflow')
    def step(file,*args):subprocess.run([sys.executable,str(HERE/file),*map(str,args)],check=True)
    step('statistical_engine.py',root/'history/intermodal_history.csv','--output',root/'statistics.json','--event','BNSF=2026-10-24','--event','UP=2026-10-24')
    step('generate_report.py',root/'history/intermodal_history.csv','--stats',root/'statistics.json','--out',root/'report')
    xlsx=root/'report/INI_weekly_dashboard.xlsx';step('export_portable.py',root/'report/report.json','--output',xlsx)
    step('verify_package.py',root)
    if sha(source)!=source_hash:raise ValueError('Original master changed')
    # Persist only after complete validated package; never overwrite archived source files.
    home.mkdir(parents=True,exist_ok=True);(home/'raw').mkdir(exist_ok=True)
    for item in m['fetched']:
        name='portal_'+item['period_end']+'.json'; dst=home/'raw'/name; src=root/'history'/name
        if dst.exists() and sha(dst)!=sha(src):raise ValueError('Archived API observation already differs')
        if not dst.exists():shutil.copyfile(src,dst)
    shutil.copyfile(root/'history/intermodal_history.csv',home/'intermodal_history.csv')
    write_json(home/'history_manifest.json',m)
    write_json(home/'runs'/f'{report_date}.json',read_json(root/'package_validation.json'))
    save=lambda msg:persist(state,msg)
    save('Archive validated INI history through '+str(report_date))
    if a.send:
        sender,recipient,password=(os.environ.get(x) for x in ('SENDER_EMAIL','RECEIVER_EMAIL','APP_PASSWORD'))
        if not all((sender,recipient,password)):raise ValueError('Required email secrets missing')
        msg=make_message(read_json(root/'report/report.json'),xlsx,sender,recipient)
        host=os.getenv('SMTP_HOST') or 'smtp.mail.yahoo.com';port=int(os.getenv('SMTP_PORT') or 465)
        outcome=deliver(ledger,read_json(root/'report/report.json'),xlsx,save,lambda:smtp_send(msg,sender,password,host,port));print('INI delivery: '+outcome)
    else:print('Validated live history archived; email disabled.')
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--master',type=Path,required=True);p.add_argument('--state',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--through',type=date.fromisoformat);p.add_argument('--send',action='store_true');run(p.parse_args())
if __name__=='__main__':main()
