"""Read a public hh.ru vacancy without cookies or an account. Python 3.9+."""
import json
import re
import sys
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


def canonical(url):
    match = re.fullmatch(
        r"https://(?:[a-z0-9-]+\.)?hh\.ru/vacancy/([0-9]{1,15})/?(?:[?#].*)?",
        url.strip(), re.IGNORECASE,
    )
    return "https://hh.ru/vacancy/" + match.group(1) if match else None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Vacancy(HTMLParser):
    def __init__(self):
        super().__init__()
        self.section = None
        self.depth = 0
        self.parts = {"title": [], "description": [], "format": []}

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "img", "hr", "input", "meta", "link", "source", "wbr"):
            if self.section and tag == "br":
                self.parts[self.section].append("\n")
            return
        if not self.section:
            marker = dict(attrs).get("data-qa")
            if marker == "vacancy-description":
                self.section = "description"
            elif marker == "vacancy-title" or tag == "h1":
                self.section = "title"
            elif marker == "work-formats-text":
                self.section = "format"
        if self.section:
            self.depth += 1
            if tag in ("p", "li", "div", "h2", "h3"):
                self.parts[self.section].append("\n")

    def handle_endtag(self, tag):
        if self.section:
            self.depth -= 1
            if self.depth == 0:
                self.section = None

    def handle_data(self, data):
        if self.section:
            self.parts[self.section].append(data)

    def value(self, key):
        return "\n".join(
            line for raw in "".join(self.parts[key]).splitlines()
            if (line := " ".join(raw.split()))
        )


def read(url):
    request = Request(url, headers={"User-Agent": "JobMatching/0.2"})
    with build_opener(NoRedirect).open(request, timeout=15) as response:
        page = response.read(4000000).decode("utf-8", "replace")
    parser = Vacancy()
    parser.feed(page)
    description = parser.value("description")
    if not description or not parser.value("title"):
        return {"error": "Описание недоступно. Проверьте доступ к странице."}
    return {
        "title": parser.value("title"),
        "description": description,
        "work_format": parser.value("format"),
    }


def main(urls):
    seen = set()
    for number, source in enumerate(urls, 1):
        url = canonical(source)
        if not url:
            yield {"number": number, "error": "Нужна прямая ссылка на вакансию hh.ru"}
            continue
        if url in seen:
            continue
        seen.add(url)
        try:
            result = read(url)
        except HTTPError as error:
            result = {"error": "HTTP " + str(error.code)}
        except (URLError, TimeoutError, OSError):
            result = {"error": "Страница недоступна по сети"}
        yield {"number": number, "url": url, **result}
        if "error" in result and result["error"] != "HTTP 404":
            break


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for row in main(sys.argv[1:]):
        print(json.dumps(row, ensure_ascii=False))
