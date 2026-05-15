from collector.connectors.generic_html import GenericHtmlTenderConnector


class ShGgzyTenderConnector(GenericHtmlTenderConnector):
    name = "shggzy"
    default_source_name = "\u4e0a\u6d77\u5e02\u516c\u5171\u8d44\u6e90\u4ea4\u6613\u5e73\u53f0"
    default_base_url = "https://www.shggzy.com/"

    def __init__(self) -> None:
        super().__init__(
            name=self.name,
            default_source_name=self.default_source_name,
            default_base_url=self.default_base_url,
            list_paths=("/",),
            region_name="\u4e0a\u6d77\u5e02",
            industry_tags=(
                "\u4e0a\u6d77\u516c\u5171\u8d44\u6e90\u4ea4\u6613",
                "\u516c\u5171\u8d44\u6e90\u4ea4\u6613",
            ),
            url_allow_patterns=(r"/jyxxjygg/",),
        )
