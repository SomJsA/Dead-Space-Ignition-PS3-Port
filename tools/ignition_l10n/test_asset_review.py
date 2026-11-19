"""Semantic import guards: editing is allowed without losing original identity."""
import copy
import unittest
try:
    from .workbook import apply_asset_rows
except ImportError:
    from workbook import apply_asset_rows

HEADERS=['条目 ID','英文原文 / OCR','翻译初稿','人工定稿','处理状态','备注','资源文件','位置 / 图像键','源文本 SHA-256','源包 SHA-256','关联 / 图像路径']


class AssetImportTests(unittest.TestCase):
    def setUp(self):
        record=dict(id='image:screen:1234',source_display='LOCKED\nACCESS DENIED',machine='已锁定\n拒绝访问',human='',status='待校对',notes='',resource='screen_en.stz',key='1234',source_sha256='a'*64,resource_sha256='b'*64,detail='images/screen.jpg',import_supported=False)
        self.audit={'review_sheets':{'图片英文核对':[record]},'game_resources_modified':False}
        fields=['id','source_display','machine','human','status','notes','resource','key','source_sha256','resource_sha256','detail']
        self.sheets={'图片英文核对':{7:dict(zip('ABCDEFGHIJK',HEADERS)),8:dict(zip('ABCDEFGHIJK',[record[k] for k in fields]))}}

    def test_human_edits_roundtrip_without_claiming_resource_import(self):
        cells=self.sheets['图片英文核对'][8]
        cells.update(D='已锁定\n禁止访问',E='已校对',F='人工核对门禁屏幕')
        result=apply_asset_rows(self.audit,self.sheets)
        self.assertEqual(result['review_sheets']['图片英文核对'][0]['human'],'已锁定\n禁止访问')
        self.assertFalse(result['game_resources_modified'])
        self.assertFalse(result['review_sheets']['图片英文核对'][0]['import_supported'])
        self.assertEqual(self.audit['review_sheets']['图片英文核对'][0]['human'],'')

    def test_identity_or_formula_mutations_rejected(self):
        for column,value in [('A','other-id'),('B','UNLOCKED'),('G','other.stz'),('H','9999'),('I','c'*64),('J','d'*64),('K','other.jpg'),('D_formula',True)]:
            with self.subTest(column=column):
                sheets=copy.deepcopy(self.sheets);sheets['图片英文核对'][8][column]=value
                with self.assertRaises(ValueError):apply_asset_rows(self.audit,sheets)

    def test_missing_duplicate_and_empty_approval_rejected(self):
        for mutation in ('missing','duplicate','approval'):
            with self.subTest(mutation=mutation):
                sheets=copy.deepcopy(self.sheets);rows=sheets['图片英文核对']
                if mutation=='missing':del rows[8]
                elif mutation=='duplicate':rows[9]=dict(rows[8])
                else:rows[8]['E']='已校对'
                with self.assertRaises(ValueError):apply_asset_rows(self.audit,sheets)


if __name__=='__main__':unittest.main()
