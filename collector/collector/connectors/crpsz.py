from collector.connectors.generic_html import GenericHtmlTenderConnector


class CrpszTenderConnector(GenericHtmlTenderConnector):
    name = "crpsz"
    default_source_name = "华润守正采购交易平台"
    default_base_url = "http://www.crpsz.com/"

    def __init__(self) -> None:
        super().__init__(
            name=self.name,
            default_source_name=self.default_source_name,
            default_base_url=self.default_base_url,
            list_paths=[
                "/",
                "/zbxx/006001/006001001/secondpagejy.html",
                "/zbxx/006001/006001002/secondpagejy.html",
                "/zbxx/006001/006001003/secondpagejyNoStatuw.html",
                "/zbxx/006001/006001004/secondpagejyNoStatuw.html",
                "/zbxx/006001/006001005/secondpagejyNoStatuw.html",
                "/zbxx/006002/006002001/secondpagejy.html",
                "/zbxx/006002/006002002/secondpagejy.html",
                "/zbxx/006002/006002003/secondpagejyNoStatuw.html",
                "/zbxx/006002/006002004/secondpagejy.html",
            ],
            region_name="全国",
            industry_tags=["企业采购", "华润守正"],
            url_allow_patterns=[r"/\d{8}/[0-9a-f-]+\.html$"],
            referer_path="/",
        )

    def _matches(self, title: str, list_text: str, url: str) -> bool:
        return any(pattern.search(url) for pattern in self.url_allow_patterns)
