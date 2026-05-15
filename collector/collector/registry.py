from typing import Dict

from collector.connectors.base import TenderConnector
from collector.connectors.cebpub import CebpubTenderConnector
from collector.connectors.ccgp import CcgpTenderConnector
from collector.connectors.cmcc import CmccTenderConnector
from collector.connectors.cntcitc import CntcitcTenderConnector
from collector.connectors.crpsz import CrpszTenderConnector
from collector.connectors.gdggzy import GdGgzyTenderConnector
from collector.connectors.ggzy import GgzyTenderConnector
from collector.connectors.ibrief import IbriefTenderConnector
from collector.connectors.jscgp import JsCgpTenderConnector
from collector.connectors.jsggzy import JsGgzyTenderConnector
from collector.connectors.mock import MockTenderConnector
from collector.connectors.sgcc import SgccTenderConnector
from collector.connectors.shggzy import ShGgzyTenderConnector
from collector.connectors.yfbzb import YfbzbTenderConnector
from collector.connectors.zycg import ZycgTenderConnector
from collector.connectors.zjggzy import ZjGgzyTenderConnector


CONNECTORS: Dict[str, TenderConnector] = {
    CebpubTenderConnector.name: CebpubTenderConnector(),
    CcgpTenderConnector.name: CcgpTenderConnector(),
    CmccTenderConnector.name: CmccTenderConnector(),
    CntcitcTenderConnector.name: CntcitcTenderConnector(),
    CrpszTenderConnector.name: CrpszTenderConnector(),
    GdGgzyTenderConnector.name: GdGgzyTenderConnector(),
    GgzyTenderConnector.name: GgzyTenderConnector(),
    IbriefTenderConnector.name: IbriefTenderConnector(),
    JsCgpTenderConnector.name: JsCgpTenderConnector(),
    JsGgzyTenderConnector.name: JsGgzyTenderConnector(),
    MockTenderConnector.name: MockTenderConnector(),
    SgccTenderConnector.name: SgccTenderConnector(),
    ShGgzyTenderConnector.name: ShGgzyTenderConnector(),
    YfbzbTenderConnector.name: YfbzbTenderConnector(),
    ZycgTenderConnector.name: ZycgTenderConnector(),
    ZjGgzyTenderConnector.name: ZjGgzyTenderConnector(),
}


def get_connector(name: str) -> TenderConnector:
    try:
        return CONNECTORS[name]
    except KeyError as exc:
        available = ", ".join(sorted(CONNECTORS.keys()))
        raise ValueError(f"Unknown connector: {name}. Available: {available}") from exc
