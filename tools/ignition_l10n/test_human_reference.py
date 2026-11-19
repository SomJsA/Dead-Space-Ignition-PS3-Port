"""Reference-sheet edits must survive reimport without altering original timing."""
import copy
import unittest
try:
    from .workbook import apply_human_reference_rows
except ImportError:
    from workbook import apply_human_reference_rows


class HumanReferenceImportTests(unittest.TestCase):
    def setUp(self):
        self.row=dict(track='主片人工稿',line=1,start='00:00:01,000',end='00:00:03,500',text='让我们重归一体。\n原人工稿',style='对白',source_file='main.tsv')
        headers=['字幕轨','条目','开始','结束','人工稿','原样式','来源文件']
        values=[self.row[k] for k in ['track','line','start','end','text','style','source_file']]
        self.catalog={'human_references':[self.row]}
        self.sheets={'已有人工字幕':{7:dict(zip('ABCDEFG',headers)),8:dict(zip('ABCDEFG',map(str,values)))}}

    def test_text_and_style_edits_survive_and_source_is_unchanged(self):
        self.sheets['已有人工字幕'][8].update(E='让我们完整。\n人工修订',F='对白（已校对）')
        result=apply_human_reference_rows(self.catalog,self.sheets)
        self.assertEqual(result[0]['text'],'让我们完整。\n人工修订')
        self.assertEqual(result[0]['style'],'对白（已校对）')
        self.assertEqual(result[0]['start'],self.row['start'])
        self.assertEqual(self.row['text'],'让我们重归一体。\n原人工稿')

    def test_identity_timing_formula_and_empty_text_edits_are_rejected(self):
        for column,value in [('A','别的字幕轨'),('B','2'),('G','different.tsv'),('C','00:00:02,000'),('D','00:00:03,000'),('E_formula',True),('F_formula',True),('E',''),('E','nul\0text'),('F','nul\0style')]:
            with self.subTest(column=column,value=value):
                sheets=copy.deepcopy(self.sheets);sheets['已有人工字幕'][8][column]=value
                with self.assertRaises(ValueError):apply_human_reference_rows(self.catalog,sheets)

    def test_missing_sheet_rows_duplicate_and_headers_are_rejected(self):
        for mutation in ['sheet','row','duplicate','header']:
            with self.subTest(mutation=mutation):
                sheets=copy.deepcopy(self.sheets)
                if mutation=='sheet':del sheets['已有人工字幕']
                elif mutation=='row':del sheets['已有人工字幕'][8]
                elif mutation=='duplicate':sheets['已有人工字幕'][9]=dict(sheets['已有人工字幕'][8])
                else:sheets['已有人工字幕'][7]['E']='别的列'
                with self.assertRaises(ValueError):apply_human_reference_rows(self.catalog,sheets)

    def test_unedited_rows_preserve_original_order(self):
        second=dict(self.row,line=2,text='第二条')
        self.catalog['human_references'].append(second)
        self.sheets['已有人工字幕'][9]=dict(self.sheets['已有人工字幕'][8])
        self.sheets['已有人工字幕'][9].update(B='2',E='第二条')
        self.sheets['已有人工字幕'][8],self.sheets['已有人工字幕'][9]=self.sheets['已有人工字幕'][9],self.sheets['已有人工字幕'][8]
        self.assertEqual(apply_human_reference_rows(self.catalog,self.sheets),self.catalog['human_references'])


if __name__=='__main__':unittest.main()
