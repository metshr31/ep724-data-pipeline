"""Send the consolidated workbook using the existing GitHub SMTP secrets."""
import json, os, smtplib, ssl
from email.message import EmailMessage
from pathlib import Path
ROOT=Path(__file__).resolve().parent
marker=ROOT/'output/delivery.json'
test = os.getenv('EP724_TEST_EMAIL', '').lower() == 'true'
if not test and not marker.exists():
    print('No new reporting week; no email sent.')
    raise SystemExit(0)
msg=EmailMessage()
msg['From']=os.environ['SENDER_EMAIL']; msg['To']=os.environ['RECEIVER_EMAIL']
if test:
    file=ROOT/'EP724 Master.xlsx'
    msg['Subject']='TEST - EP724 GitHub email delivery'
    msg.set_content('This is a manual email delivery test. The existing EP724 master is attached. No data was changed or appended.')
    filename='EP724 Master - TEST.xlsx'
else:
    info=json.loads(marker.read_text())
    file=Path(info['file']); date=info['report_date']
    msg['Subject']=f'EP724 Consolidated Data through {date}'
    msg.set_content(f"The updated EP724 workbook is attached.\nReporting date: {date}\nCritical intermodal rows validated: {info['critical_passed']}\nPopulated rows: {info['filled_rows']}\nBlank rows: {info['blank_rows']} (including unavailable Chicago data and historical rows).\nThe original worksheet and cell locations are preserved. See validation.json for exceptions.\n")
    filename=f'EP724 Consolidated Data through {date}.xlsx'
    msg.add_attachment((ROOT/'output/validation.json').read_bytes(),maintype='application',subtype='json',filename='validation.json')
msg.add_attachment(file.read_bytes(),maintype='application',subtype='vnd.openxmlformats-officedocument.spreadsheetml.sheet',filename=filename)
with smtplib.SMTP_SSL(os.getenv('SMTP_HOST') or 'smtp.mail.yahoo.com',int(os.getenv('SMTP_PORT') or '465'),context=ssl.create_default_context(),timeout=120) as smtp:
    smtp.login(os.environ['SENDER_EMAIL'],os.environ['APP_PASSWORD']); smtp.send_message(msg)
print('Test email sent' if test else f'Email sent for {date}')
