import scrapy

class HudarTestSpider(scrapy.Spider):
    name = "hudar_scraper"
    allowed_domains = ["acquisition.gov"]
    start_urls = ["https://www.acquisition.gov/hudar"]
    TARGET_PARTS = ["2452"]

    def parse(self, response):

        # keep info from table
        rows = response.xpath("//table/tbody/tr")
        for row in rows:
            part_number = row.xpath(".//td[contains(@class, 'views-field-field-part-number')]/a/text()").get()
            part_title  = row.xpath(".//td[contains(@class, 'views-field-title')]/text()").get()
            part_url    = row.xpath(".//td[contains(@class, 'views-field-field-part-number')]/a/@href").get()
            part_print  = row.xpath(".//td[contains(@class, 'views-field-nid')]/a/@href").get()
            part_pdf    = row.xpath(".//td[contains(@class, 'views-field-nid-1')]/a/@href").get()

            yield {
                "part_number": part_number.strip().split(' ')[1] if part_number else None,
                "part_title": part_title.strip() if part_number else None,
                "part_url": response.urljoin(part_url) if part_url else None,
                "part_print_url": response.urljoin(part_print) if part_print else None,
                "part_pdf_url": response.urljoin(part_pdf) if part_pdf else None,
            }

            if part_number.strip().split(' ')[1] in self.TARGET_PARTS:
                yield response.follow(
                    response.urljoin(part_url),
                    callback=self.parse_next,
                    meta={"part_number": part_number, "part_title": part_title}
                )

    def parse_next(self, response):
        sub_path = response.xpath("//div[contains(@class, 'parentlink')]/a/@href").get()
        part_pdf_url = response.xpath("//li/a[contains(@id,'download-pdf')]/@href").get()
        part_print_url = response.xpath("//li/a[contains(@id,'download-pdf')]/@href").get()
        base_url = response.url.split('/hudar/')[0]

        # make full URL
        next_url = base_url + sub_path

        yield scrapy.Request(
            next_url,
            callback=self.parse_link,
            meta={'part_pdf_url': response.urljoin(part_pdf_url), 'part_print_url': response.urljoin(part_print_url)}
        )

    def parse_link(self, response):
        part_pdf_url = response.meta.get("part_pdf_url")
        part_print_url = response.meta.get("part_print_url")

        # grab all hrefs as list of strings
        links = response.xpath(
            "//li[a[contains(@href,'part-2452')]]/ul/li/a[contains(@title,'-') and not(contains(@href,'subpart'))]/@href"
        ).getall()

        for href in links:
            base_url = response.url.split('/hudar/')[0]
            next_url = base_url + href
            yield scrapy.Request(
                next_url,
                callback=self.parse_item,
                meta={'part_pdf_url': part_pdf_url, 'part_print_url': part_print_url}
            )

    def parse_item(self, response):
        base_url = response.url.split('/hudar/')[0]

        clause_id = response.xpath("//h1[contains(@class, 'title')]/span/text()").get()

        title_parts = response.xpath(
            "//h1[not(parent::span[contains(@class, 'autonumber')]) and not(ancestor::div[contains(@class, 'agov-regulation-title-text')])]/text()"
        ).getall()
        list_title = [t.strip().replace('.','') for t in title_parts if t.strip()]
        title = " ".join(list_title)

        # walk all children in order: p and table
        content_parts = []
        for node in response.xpath("//div[contains(@class,'body conbody')]/*"):
            tag = node.root.tag  # e.g. "p" or "table"

            if tag == "p":
                text = " ".join(node.xpath(".//text()").getall()).strip()
                if text and "End of clause" not in text:
                    content_parts.append(text)

            elif tag == "div":
                headers = node.xpath(".//table/thead/tr/th/text()").getall()
                headers = [h.strip() for h in headers if h.strip()]

                rows = []
                for tr in node.xpath(".//table/tbody/tr"):
                    cells = tr.xpath(".//td//text()").getall()
                    cells = [c.strip() for c in cells if c.strip()]
                    if cells:
                        rows.append(dict(zip(headers, cells)))

                # format table (Markdown style)
                if headers:
                    table_text = "\n\n---\nTable:\n"
                    table_text += " | ".join(headers) + "\n"
                    table_text += " | ".join(["---"] * len(headers)) + "\n"
                    for r in rows:
                        table_text += " | ".join(r.get(h, "") for h in headers) + "\n"
                    table_text += "---\n"
                    content_parts.append(table_text)

        content = "\n\n".join(content_parts)

        page_pdf_url = response.xpath("//li/a[contains(@id,'download-pdf')]/@href").get()
        page_print_url = response.xpath("//li/a[contains(@id,'print-page')]/@href").get()

        yield {
            "clause_id": clause_id,
            "part_number": clause_id.split('.')[0],
            "title": title,
            "content": content,   # keep order: p → table → p
            "source_url": response.url,
            "part_pdf_url": response.meta.get("part_pdf_url"),
            "part_print_url": response.meta.get("part_print_url"),
            "page_pdf_url": base_url + page_pdf_url if page_pdf_url else None,
            "page_print_url": base_url + page_print_url if page_print_url else None,
        }
