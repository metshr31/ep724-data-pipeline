#!/usr/bin/env python3
"""Portable Excel export for the independent INI report, not the legacy STB workbook."""
import argparse,json
from pathlib import Path
import xlsxwriter

CARRIERS=('BNSF','UP','CSX','NS','CN','CPKC')
def export(r,path):
    with xlsxwriter.Workbook(str(path),{'strings_to_formulas':False,'strings_to_urls':False}) as w:
        title=w.add_format({'bold':True,'font_size':18,'font_color':'white','bg_color':'#173B55'})
        head=w.add_format({'bold':True,'font_color':'white','bg_color':'#176F75','text_wrap':True})
        wrap=w.add_format({'text_wrap':True,'valign':'top'}); dec=w.add_format({'num_format':'0.00'}); pct=w.add_format({'num_format':'+0.0%;-0.0%;0.0%'}); integer=w.add_format({'num_format':'#,##0'})
        def table(name,headers,rows,widths,formats=None,height=22):
            s=w.add_worksheet(name);s.hide_gridlines(2);s.merge_range(0,0,0,len(headers)-1,name.upper()+' | '+r['report_date'],title);s.set_row(0,30);s.write_row(2,0,headers,head);s.set_row(2,30);s.freeze_panes(3,1)
            for j,width in enumerate(widths):s.set_column(j,j,width)
            for i,row in enumerate(rows,3):
                s.set_row(i,height)
                for j,v in enumerate(row):s.write(i,j,v,(formats or {}).get(j))
            s.autofilter(2,0,max(3,len(rows)+2),len(headers)-1);return s
        p=r['profiles']; assert tuple(x['railroad'] for x in p)==CARRIERS
        keys=('railroad','loaded_per_1000_4w','delay_burden_4w','volume_yoy','burden_yoy','burden_prev4','burden_vs_median_alt','quality')
        s=table('Dashboard',['Carrier','Idle index','Delay burden','Volume YoY','Burden YoY','Vs prior 4w','Vs alt median','Scope / quality'],[[x[k] for k in keys] for x in p],[13,14,15,14,14,16,18,38],{1:dec,2:dec,3:pct,4:pct,5:pct,6:pct,7:wrap},30)
        s.merge_range('A11:H11','Within-carrier comparisons only. CN/CPKC scope unverified. CSX windows containing Nov. 4, 2026 are incomplete; see Weekly Trends. Blank means unavailable.',wrap);s.set_row(10,32)
        ch=w.add_chart({'type':'column'});ch.add_series({'categories':['Dashboard',3,0,8,0],'values':['Dashboard',3,6,8,6],'fill':{'color':'#176F75'}});ch.set_title({'name':'Burden versus own seasonal median'});ch.set_y_axis({'num_format':'0%'});ch.set_legend({'none':True});s.insert_chart('A13',ch)
        table('Reporting Leads',['Carrier','Signal','Evidence','Question','Scope'],[[x[k] for k in ('railroad','rule','evidence','reporting_question','scope_note')] for x in r['leads']],[13,30,44,66,34],{j:wrap for j in range(5)},48)
        hk=('railroad','report_date','year','equipment','burden','volume','daily_loaded','quality');tk=('railroad','report_date','equipment','burden','volume','speed','quality')
        table('Historical',['Carrier','Report date','Year','Idle index','Delay burden','Units handled','Daily loaded idle','Quality'],[[x[k] for k in hk] for x in r['historical']],[13,15,9,14,15,18,18,28],{3:dec,4:dec,5:integer,6:dec,7:wrap})
        table('Weekly Trends',['Carrier','Report date','Idle index','Delay burden','Units handled','Speed mph','Quality'],[[x[k] for k in tk] for x in r['trends']],[13,15,14,15,18,15,28],{2:dec,3:dec,4:integer,5:dec,6:wrap})
        for c in CARRIERS:
            rows=[x for x in r['trends'] if x['railroad']==c];s=table(c,['Report date','Idle index','Delay burden','Units handled','Speed mph','Quality'],[[x[k] for k in tk[1:]] for x in rows],[16,14,15,18,15,28],{1:dec,2:dec,3:integer,4:dec,5:wrap})
            ch=w.add_chart({'type':'line'})
            for col,color in ((1,'#176F75'),(2,'#547C9B')):ch.add_series({'name':[c,2,col],'categories':[c,3,0,2+len(rows),0],'values':[c,3,col,2+len(rows),col],'line':{'color':color,'width':2}})
            ch.set_title({'name':'13-week normalized congestion trend'});ch.set_legend({'position':'bottom'});ch.show_blanks_as('gap');s.insert_chart('A19',ch)
            x=next(x for x in p if x['railroad']==c);s.set_column(8,8,29);s.set_column(9,9,16)
            for i,(label,k) in enumerate([('Daily loaded idle','loaded_4w'),('Daily empty idle','empty_4w'),('Cars on line','cars_4w'),('Daily train holds','holds_4w'),('All-year median burden','burden_median'),('Alt median burden','burden_median_alt')],18):s.write(i,8,label);s.write(i,9,x[k],dec)
        table('Research Index',['Carrier','Test','Method','Status','Release','Result excerpt'],[[x['railroad'],x['test'],x['method'],x['status'],x['release'],x['detail'][:240]] for x in r['research']],[13,9,28,16,28,75],{j:wrap for j in range(2,6)},42)
        table('Methodology',['Topic','Definition'],r['notes'],[28,112],{0:wrap,1:wrap},50)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args();export(json.loads(a.report.read_text()),a.output)
if __name__=='__main__':main()
