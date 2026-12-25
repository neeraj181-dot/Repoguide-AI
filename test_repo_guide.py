import base64
import unittest
from repo_guide import parse_repo, setup_sections, beginner_issues, inspect_repo, GuideError

class RepoGuideTests(unittest.TestCase):
    def test_repo(self):
        self.assertEqual(parse_repo("https://github.com/owner/repo.git"),("owner","repo"))
        self.assertEqual(parse_repo("owner/repo"),("owner","repo"))
        for val in ["https://github.com.evil/owner/repo","https://github.com/a/b/blob/main/file","https://github.com/a/..","http://github.com/a/b","https://github.com/a/b?x=1"]:
            with self.subTest(val=val), self.assertRaises(GuideError):
                parse_repo(val)
    def test_setup(self):
        source="# Project\n## Run locally\nUse Node 22.\n    npm install\n## Old architecture\nCloud hosting was used.\n"
        data=setup_sections(source,"https://github.com/a/b/blob/"+"a"*40+"/README.md")
        self.assertEqual(len(data),1)
        self.assertIn("npm install",data[0]["text"])
        self.assertNotIn("Cloud hosting",data[0]["text"])
    def test_issues(self):
        label=[{"name":"good first issue"}]
        fixture=[{"number":1,"state":"open","labels":label},{"number":2,"state":"closed","labels":label},{"number":3,"state":"open","labels":label,"pull_request":{}}]
        self.assertEqual([i["number"] for i in beginner_issues(fixture,"https://github.com/a/b")],[1])
    def test_full(self):
        sha="a"*40
        doc="## Run locally\n    npm install\n## Archived features\nCloud"
        def mock(path):
            if path=="/repos/o/r": return {"default_branch":"main","description":"Sample"}
            if "/commits/" in path: return {"sha":sha}
            if "/git/trees/" in path: return {"tree":[{"type":"blob","path":"README.md"},{"type":"blob","path":"src/modules/doctor/Doctor.jsx"}]}
            if "/contents/" in path: return {"encoding":"base64","content":base64.b64encode(doc.encode()).decode(),"size":len(doc)}
            if "/issues?" in path: return [{"number":1,"state":"open","labels":[{"name":"good first issue"}]}]
            raise AssertionError(path)
        result=inspect_repo("o/r",get=mock)
        self.assertEqual(result["sha"],sha)
        self.assertIn("src/modules/doctor/Doctor.jsx",result["paths"])
        self.assertIn("npm install",result["setup"][0]["text"])
        self.assertEqual(len(result["issues"]),1)
if __name__=="__main__":
    unittest.main()
