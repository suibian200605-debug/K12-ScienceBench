import unittest,json
from score_dev import mark,summary,compare
class Checks(unittest.TestCase):
    def key(self,t):
        return dict(id='q',question_type=t,stage='高中',subject='物理',choice_keys=list("ABCD"),
            canonical_prediction=['A','C'] if t=='multiple_choice' else ['B'],accepted_per_blank=[['0.5','1/2']])
    def run_one(self,t,v,mode='r02',end='stop'):
        text=json.dumps({'prediction':v}) if mode=='r02' else v
        return mark(self.key(t),dict(response=text,finish=end),mode)
    def test_multiple(self):
        for v,r in [(['C','A'],None),(['A'],'missing_options'),(['A','C','D'],'extra_options'),(['B','C'],'missing_and_extra_options'),(['C','C'],'invalid_format')]:
            self.assertEqual(self.run_one('multiple_choice',v)['loss_reason'],r)
    def test_fill(self):
        for val,c in [(' ０．５ ',1),('1/2',1),('0.500',0),('0.5m',0)]:
            for mode in ('r01','r02'):
                self.assertEqual(self.run_one('fill_blank',val if mode=='r01' else [val],mode)['score'],c)
    def test_failed(self):
        k=self.key('single_choice')
        for raw,err in [(None,'not_attempted'),({},'request_failed'),({'response':'', 'finish':'stop'},'missing_prediction'),
                        ({'response':'answer','finish':'stop'},'parse_error'),({'response':'B','finish':'length'},'invalid_format')]:
            self.assertEqual(mark(k,raw,'r02')['loss_reason'],err)
    def test_common(self):
        key=self.key('single_choice')
        doc1=[self.run_one('single_choice','A','r01')]
        doc2=[self.run_one('single_choice',['B'])]
        self.assertIsNone(summary(doc2,{'q':key})['macro_by_type'])
        c=compare({'2b-r01':{'predictions':doc1},'2b-r02':{'predictions':doc2}},{'q':key})
        self.assertEqual(c['pairs']['2b']['wrong_to_right'],1)
        self.assertEqual(c['common_n'],1)
if __name__=='__main__':unittest.main()
