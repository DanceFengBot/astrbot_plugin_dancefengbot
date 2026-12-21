"""HTTP 日志脱敏：手机号与验证码不得出现在请求日志里。"""

PHONE = "13800000000"


def test_graph_code_url_hides_phone() -> None:
    # 延迟导入：包入口要等 conftest 的 nonebot driver 初始化后才能 import
    from nonebot_plugin_dancefengbot.utils.http import _redact_query

    url = f"https://dancedemo.shenghuayule.com/Dance/api/Common/GetGraphCode?phone={PHONE}"
    out = _redact_query(url)
    assert PHONE not in out
    assert "phone=" in out


def test_sms_code_url_hides_phone_and_code() -> None:
    from nonebot_plugin_dancefengbot.utils.http import _redact_query

    url = "https://dancedemo.shenghuayule.com/Dance/api/Common/GetSMSCode" f"?phone={PHONE}&graphCode=ab12c"
    out = _redact_query(url)
    assert PHONE not in out
    assert "ab12c" not in out


def test_plain_query_untouched() -> None:
    from nonebot_plugin_dancefengbot.utils.http import _redact_query

    url = "https://dancedemo.shenghuayule.com/Dance/api/User/GetMusicRankingNew?musicIndex=0&page=2"
    out = _redact_query(url)
    assert "musicIndex=0" in out
    assert "page=2" in out
