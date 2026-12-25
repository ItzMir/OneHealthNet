import unittest
from app.download_medlineplus_tests import extract_test_urls, extract_page_chunks


class MedlinePlusDownloaderTests(unittest.TestCase):
    def test_only_medical_test_paths_are_collected(self):
        html = "<html><main><a href='/lab-tests/creatinine-test/'>Creatinine</a><a href='/health-topics/diabetes/'>Diabetes</a><a href='https://evil.example/lab-tests/test/'>bad</a></main></html>"
        urls = extract_test_urls(html)
        self.assertEqual(urls, ["https://medlineplus.gov/lab-tests/creatinine-test/"])

    def test_cardiometabolic_pages_are_prioritized_for_small_samples(self):
        html = """<html><main>
        <a href='/lab-tests/17-hydroxyprogesterone-test/'>17-Hydroxyprogesterone Test</a>
        <a href='/lab-tests/creatinine-test/'>Creatinine Test</a>
        <a href='/lab-tests/diabetes-tests/'>Diabetes Tests</a>
        </main></html>"""
        urls = extract_test_urls(html)
        self.assertEqual(set(urls[:2]), {
            "https://medlineplus.gov/lab-tests/creatinine-test/",
            "https://medlineplus.gov/lab-tests/diabetes-tests/",
        })
        self.assertEqual(urls[2], "https://medlineplus.gov/lab-tests/17-hydroxyprogesterone-test/")

    def test_page_text_excludes_sitewide_banner_noise(self):
        text = "This is a medical test description with enough detail to create a useful passage. " * 4
        html = f"""<html><body><main>
        <div class='usa-banner'><p>Official websites use .gov</p><p>A .gov website belongs to an official government organization in the United States.</p></div>
        <h1>Creatinine Test</h1><h2>What is it?</h2><p>{text}</p>
        </main><footer>Footer noise</footer></body></html>"""
        title, chunks = extract_page_chunks(html, "https://medlineplus.gov/lab-tests/creatinine-test/")
        self.assertEqual(title, "Creatinine Test")
        self.assertTrue(chunks)
        combined = " ".join(x["excerpt_text"] for x in chunks)
        self.assertNotIn("Official websites use .gov", combined)
        self.assertNotIn("Footer noise", combined)
        self.assertIn("medical test description", combined)

    def test_html_bytes_respect_utf8_and_keep_curly_quotes(self):
        text = "The provider's test may show a patient’s results and preparation instructions. " * 3
        html = ("<html><head><meta charset='utf-8'></head><body><main>"
                "<h1>Blood Test</h1><h2>What is it?</h2><p>" + text + "</p>"
                "</main></body></html>").encode("utf-8")
        _, chunks = extract_page_chunks(html, "https://medlineplus.gov/lab-tests/sample/")
        self.assertTrue(chunks)
        combined = " ".join(x["excerpt_text"] for x in chunks)
        self.assertIn("patient’s", combined)
        self.assertNotIn("patientâ€™s", combined)


if __name__ == "__main__":
    unittest.main()
