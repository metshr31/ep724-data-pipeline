import tempfile,unittest
from datetime import date
from pathlib import Path
from weekly_delivery import deliver,delivery_status,expected_friday,make_message,read_json
class TestDelivery(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.p=Path(self.tmp.name)
        self.xlsx=self.p/'test.xlsx';self.xlsx.write_bytes(b'fixture')
        self.ledger=self.p/'delivery'/'2026-12-09.json'
        self.report={'report_date':'2026-12-09','profiles':[],'leads':[]}
    def tearDown(self):self.tmp.cleanup()
    def test_calendar(self):
        for day in (9,10,11,12,13,14,15):self.assertEqual(expected_friday(date(2026,12,day)),date(2026,12,4))
    def test_claim_and_duplicate(self):
        calls=[]
        def save(m):calls.append(delivery_status(self.ledger))
        def send():calls.append('smtp')
        self.assertEqual(deliver(self.ledger,self.report,self.xlsx,save,send),'sent')
        self.assertEqual(calls,['attempting','smtp','sent'])
        self.assertEqual(deliver(self.ledger,self.report,self.xlsx,save,send),'already_sent')
        self.assertEqual(len(calls),3)
    def test_uncertain_delivery(self):
        def bad():raise RuntimeError('SMTP interrupted')
        with self.assertRaises(RuntimeError):deliver(self.ledger,self.report,self.xlsx,lambda m:None,bad)
        self.assertEqual(delivery_status(self.ledger),'attempting')
        with self.assertRaises(RuntimeError):deliver(self.ledger,self.report,self.xlsx,lambda m:None,lambda:self.fail('Duplicate SMTP'))
    def test_claim_push_failure(self):
        def bad(m):raise RuntimeError('claim persistence failed')
        with self.assertRaises(RuntimeError):deliver(self.ledger,self.report,self.xlsx,bad,lambda:self.fail('Unclaimed SMTP'))
    def test_message(self):
        msg=make_message(self.report,self.xlsx,'sender@example.com','recipient@example.com')
        self.assertEqual(msg['Message-ID'],'<ini-2026-12-09@example.com>')
        self.assertEqual(next(msg.iter_attachments()).get_payload(decode=True),b'fixture')
if __name__=='__main__':unittest.main()
