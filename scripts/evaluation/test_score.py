import unittest
from score import grade,counts,summary,subset,norm

class GradeTest(unittest.TestCase):
    def key(self,t,ans,reason=None):
        return dict(id="q",question_type=t,answers=ans,choice_keys=list("ABCD"),reason=reason,subject="物理",stage="高中",modality="图文",image_type="仅题干图",figure_review="合格")
    def response(self,t,answer,text,reason=None,finish="stop"):
        return grade(self.key(t,answer,reason),dict(response=text,finish=finish))
    def test_choice(self):
        runner=lambda x:self.response("single_choice",["B"],x)
        self.assertEqual(runner("B")["score"],1)
        self.assertEqual(runner("D")["score"],0)
        for x in ("bb","AD","E","不能确定","AA"):
            self.assertEqual(runner(x)["loss_reason"],"invalid_format")
        self.assertEqual(runner(" ")["loss_reason"],"missing_prediction")
    def test_multi(self):
        runner=lambda x:self.response("multiple_choice",["A","C"],x)
        self.assertEqual(runner("CA")["score"],1)
        for v,key in [("A","missing_options"),("ACD","extra_options"),("AA","invalid_format"),("BCD","missing_and_extra_options")]:
            self.assertEqual(runner(v)["loss_reason"],key)
    def test_fill(self):
        go=lambda x:self.response("fill_blank",["1/2；m²","0.5；m²"],x)
        self.assertEqual(go(" ０．５ ; m² ")["score"],1)
        self.assertEqual(go("1/2；m²")["score"],1)
        self.assertEqual(go("m²;1/2")["score"],0)
        self.assertEqual(go("0.5；m2")["score"],0)
        self.assertEqual(go("0.5；")["loss_reason"],"invalid_format")
        self.assertEqual(go("0.500；m²")["score"],0)
        self.assertEqual(norm(" ａ¹　"),"a¹")
    def test_hold_and_errors(self):
        key=self.key("short_answer",["甲"],"manual_review")
        row=grade(key,dict(response="甲",finish="stop"))
        self.assertIsNone(row["score"])
        self.assertEqual(row["prediction"],["甲"])
        self.assertEqual(row["loss_reason"],"manual_review")
        self.assertEqual(grade(key,dict(response="甲",finish="length"))["loss_reason"],"invalid_format")
        self.assertEqual(grade(key,None)["loss_reason"],"not_attempted")
        self.assertEqual(grade(key,{})["loss_reason"],"request_failed")
        self.assertEqual(grade(key,dict(response=[]))["loss_reason"],"parse_error")
        s=summary([row],{"q":key})
        self.assertIsNone(s["macro_by_type"])
        self.assertEqual(s["unscored"],1)
        self.assertEqual(s["valid"],0)
    def test_macro(self):
        names=["single_choice","single_choice","multiple_choice","fill_blank"]
        keys={str(i):self.key(t,["B"]) for i,t in enumerate(names)}
        items=[dict(id=str(i),score=int(i<2),loss_reason=None if i<2 else "incorrect") for i in range(4)]
        s=subset(items,keys)
        self.assertAlmostEqual(s["macro_by_type"],1/3)
        self.assertAlmostEqual(s["accuracy"],0.5)
        self.assertIsNone(subset(items[:3],keys)["macro_by_type"])
if __name__=="__main__":unittest.main()
