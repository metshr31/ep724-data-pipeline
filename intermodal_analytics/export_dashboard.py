#!/usr/bin/env python3
"""Optional Excel adapter for INI report.json; requires artifact_tool runtime."""
import argparse,json
from pathlib import Path
from artifact_tool import Workbook,SpreadsheetFile

NAVY='#173B55'; TEAL='#176F75'; PALE='#EAF2F5'; INK='#183344'

def make(report,output,preview=None):
    wb=Workbook.create()
    def sheet(name,title,subtitle,headers,rows,widths,formats=None,heights=None):
        s=wb.worksheets.add(name); n=len(headers); end=chr(64+n)
        s.merge_cells(f'A1:{end}1');s.get_range('A1').values=[[title]]
        s.get_range(f'A1:{end}1').format={'fill':NAVY,'font':{'bold':True,'color':'#FFFFFF','size':18},'row_height':33,'vertical_alignment':'center'}
        s.merge_cells(f'A2:{end}2');s.get_range('A2').values=[[subtitle]];s.get_range(f'A2:{end}2').format={'fill':PALE,'font':{'color':INK},'wrap_text':True,'row_height':32}
        s.get_range_by_indexes(3,0,1,n).values=[headers];s.get_range(f'A4:{end}4').format={'fill':TEAL,'font':{'bold':True,'color':'#FFFFFF'},'wrap_text':True,'row_height':32,'vertical_alignment':'center'}
        if rows:
            # Static Python-generated analytical snapshot, not editable model inputs.
            s.get_range_by_indexes(4,0,len(rows),n).values=rows
            s.get_range(f'A5:{end}{4+len(rows)}').format.row_height=heights or 22
            for i in range(0,len(rows),2):s.get_range_by_indexes(4+i,0,1,n).format.fill=PALE
            for j,fmt in (formats or {}).items():s.get_range_by_indexes(4,j,len(rows),1).set_number_format(fmt)
        for j,w in enumerate(widths):s.get_range_by_indexes(0,j,1,1).format.column_width=w
        s.freeze_panes.freeze_rows(4)
        return s
    p=report['profiles'];d=report['report_date']; hist=report['historical'];tr=report['trends']; leads=report['leads'];res=report['research']
    s=sheet('Dashboard','INTERMODAL NETWORK INTELLIGENCE',f'{d}  |  Four-week measures  |  Within-carrier comparisons, not cross-carrier rankings',['Carrier','Idle index','Delay burden','Volume YoY','Burden YoY','Burden vs prior 4w','Burden vs alt median','Seasonal rank','Quality / scope'],[[x['railroad'],x['loaded_per_1000_4w'],x['delay_burden_4w'],x['volume_yoy'],x['burden_yoy'],x['burden_prev4'],x['burden_vs_median_alt'],f"{x['burden_rank']} of {x['burden_prior_n']+1}" if x['burden_rank'] is not None else None,x['quality']] for x in p],[13,13,15,14,14,18,18,14,34],{1:'0.00',2:'0.00',3:'+0.0%;-0.0%;0.0%',4:'+0.0%;-0.0%;0.0%',5:'+0.0%;-0.0%;0.0%',6:'+0.0%;-0.0%;0.0%'})
    s.get_range('I5:I10').format.wrap_text=True
    s.get_range('A12:I12').merge();s.get_range('A12').values=[['Positive change = more prolonged loaded-car inactivity. Blank = unavailable. CPKC has only one prior seasonal comparison.']];s.get_range('A12:I12').format.wrap_text=True;s.get_range('A12:I12').format.row_height=30
    s.get_range('A14:B19').values=[['Carrier','Burden vs alt median']]+[[x['railroad'],x['burden_vs_median_alt']] for x in p if x['railroad']!='CPKC'];s.get_range('B15:B19').set_number_format('0%')
    ch=s.charts.add('bar',s.get_range('A14:B19'));ch.bar_options.direction='column';ch.title_text='Deviation from own seasonal median';ch.has_legend=False;ch.y_axis.number_format_code='0%';ch.set_position('D14','I29')
    l=sheet('Reporting Leads','EDITORIAL REPORTING LEADS',f'{d} | Rule-based screening; verify with the carrier and original data.',['Carrier','Signal','Evidence','Reporting question','Scope / quality'],[[x[k] for k in ('railroad','rule','evidence','reporting_question','scope_note')] for x in leads],[13,29,39,65,33],heights=48);l.get_range(f'B5:E{4+len(leads)}').format.wrap_text=True
    hs=sheet('Historical','COMPARABLE FOUR-WEEK PERIODS','Nearest Wednesday in each earlier year; blanks are missing or outside combined-network history.',['Carrier','Report date','Year','Idle index','Delay burden','Units handled','Daily loaded idle','Quality'],[[x[k] for k in ('railroad','report_date','year','equipment','burden','volume','daily_loaded','quality')] for x in hist],[13,16,10,14,15,18,18,26],{3:'0.00',4:'0.00',5:'#,##0',6:'0.00'})
    ts=sheet('Weekly Trends','LAST 13 FOUR-WEEK READINGS','Overlapping windows; CSX windows containing the incomplete report are flagged.',['Carrier','Report date','Idle index','Delay burden','Units handled','Speed mph','Quality'],[[x[k] for k in ('railroad','report_date','equipment','burden','volume','speed','quality')] for x in tr],[13,16,15,16,18,15,27],{2:'0.00',3:'0.00',4:'#,##0',5:'0.00'})
    for x in p:
        c=x['railroad'];r=[z for z in tr if z['railroad']==c];s=sheet(c,c+' | INTERMODAL PROFILE',f"{d} | {x['quality']} | Trend figures are descriptive, not causal.",['Report date','Idle index','Delay burden','Units handled','Speed mph','Quality'],[[z[k] for k in ('report_date','equipment','burden','volume','speed','quality')] for z in r],[16,14,15,18,15,26],{1:'0.00',2:'0.00',3:'#,##0',4:'0.00'})
        s.get_range('A20:B26').values=[['Current four-week metrics','Value'],['Daily loaded idle',x['loaded_4w']],['Daily empty idle',x['empty_4w']],['Cars on line',x['cars_4w']],['Daily train holds',x['holds_4w']],['Median burden (all years)',x['burden_median']],['Median burden (excl. 2020–21)',x['burden_median_alt']]];s.get_range('A20:B20').format={'fill':TEAL,'font':{'bold':True,'color':'#FFFFFF'},'wrap_text':True,'row_height':30};s.get_range('A21:A26').format.wrap_text=True;s.get_range('A21:B26').format.row_height=34;s.get_range('B21:B26').set_number_format('#,##0.00')
        ch=s.charts.add('line',s.get_range('A4:C17'));ch.title_text='13-week normalized congestion trend';ch.has_legend=True;ch.legend.position='bottom';ch.x_axis.tick_label_interval=3;ch.set_position('D20','J36')
    rs=sheet('Research Index','28-TEST RESEARCH APPENDIX','Completed does not mean validated. Full numerical outputs are in research.csv and report.json.',['Carrier','Test','Method','Status','Release','Reason / result excerpt'],[[x['railroad'],x['test'],x['method'],x['status'],x['release'],x['detail'][:240]] for x in res],[13,9,27,16,27,75],heights=38)
    if res:rs.get_range(f'C5:F{4+len(res)}').format.wrap_text=True
    ms=sheet('Methodology','DEFINITIONS AND RELEASE GATES','Source: STB EP724 | Read alongside the independent Phase 4 validation report.',['Topic','Definition / policy'],report['notes'],[27,112],heights=48);ms.get_range(f'A5:B{4+len(report["notes"])}').format.wrap_text=True
    if preview:wb.render({'sheet_name':'Dashboard','range':'A1:I12','scale':1}).save(str(preview))
    print(wb.inspect({'kind':'table','range':'Dashboard!A4:I10','table_max_rows':7,'table_max_cols':9}).ndjson)
    SpreadsheetFile.export_xlsx(wb).save(str(output))

if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('report',type=Path);a.add_argument('--output',type=Path,required=True);a.add_argument('--preview',type=Path);v=a.parse_args();make(json.loads(v.report.read_text()),v.output,v.preview)
