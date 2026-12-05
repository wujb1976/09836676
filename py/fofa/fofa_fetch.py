import os
import re
import requests
import time
import concurrent.futures
import subprocess
import socket
import sys
from datetime import datetime, timezone, timedelta
from urllib.parse import quote

# ===============================
# 配置区
FOFA_URLS = {
    "https://fofa.info/result?qbase64=InVkcHh5IiAmJiBjb3VudHJ5PSJDTiI%3D": "ip.txt",
}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
}

# FOFA 官方 API：在 GitHub 仓库 Secrets 中配置 FOFA_EMAIL / FOFA_KEY
FOFA_EMAIL = os.environ.get("FOFA_EMAIL", "").strip()
FOFA_KEY = os.environ.get("FOFA_KEY", "").strip()
FOFA_API_URL = "https://fofa.info/api/v1/search/all"
FOFA_QUERY_B64 = "InVkcHh5IiAmJiBjb3VudHJ5PSJDTiI="  # "udpxy" && country="CN"
FOFA_PAGE_SIZE = int(os.environ.get("FOFA_PAGE_SIZE", "100"))
FOFA_MAX_PAGES = int(os.environ.get("FOFA_MAX_PAGES", "2"))
FOFA_ALLOW_EMPTY = os.environ.get("FOFA_ALLOW_EMPTY", "").lower() in ("1", "true", "yes")

# 免费公开 udpxy IP 列表（无需账号）。文件名已包含省份+运营商，例如 安徽电信_ip.txt
FREE_IP_SOURCES = [
    {
        "api": "https://api.github.com/repos/Wind5170/TV/contents/ip",
        "raw": "https://raw.githubusercontent.com/Wind5170/TV/main/ip/{name}",
        "suffix": "_ip.txt",
        "mode": "filename",
    },
    {
        "api": "https://api.github.com/repos/adminouyang/231006/contents/py/udpxy",
        "raw": "https://raw.githubusercontent.com/adminouyang/231006/main/py/udpxy/{name}",
        "names": ["test_ip.txt"],
        "mode": "inline_tag",
    },
]
FREE_MAX_FILES = int(os.environ.get("FREE_MAX_FILES", "0"))  # 0 = 全部

REQUEST_TIMEOUT = 30
MAX_RETRIES = 3
RETRY_SLEEP = 5

COUNTER_FILE = "py/fofa/计数.txt"
IP_DIR = "py/fofa/ip"
RTP_DIR = "py/fofa/rtp"
ZUBO_FILE = "py/fofa/zubo.txt"
IPTV_FILE = "py/fofa/IPTV.txt"

# ===============================
# 分类与映射配置
CHANNEL_CATEGORIES = {
    "央视频道": [
        "CCTV1", "CCTV2", "CCTV3", "CCTV4", "CCTV4欧洲", "CCTV4美洲", "CCTV5", "CCTV5+", "CCTV6", "CCTV7",
        "CCTV8", "CCTV9", "CCTV10", "CCTV11", "CCTV12", "CCTV13", "CCTV14", "CCTV15", "CCTV16", "CCTV17", "CCTV4K", "CCTV8K",
        "兵器科技", "风云音乐", "风云足球", "风云剧场", "怀旧剧场", "第一剧场", "女性时尚", "世界地理", "央视台球", "高尔夫网球",
        "央视文化精品", "卫生健康", "电视指南", "中学生", "发现之旅", "书法频道", "国学频道", "环球奇观"
    ],
    "卫视频道": [
        "湖南卫视", "浙江卫视", "江苏卫视", "东方卫视", "深圳卫视", "北京卫视", "广东卫视", "广西卫视", "东南卫视", "海南卫视",
        "河北卫视", "河南卫视", "湖北卫视", "江西卫视", "四川卫视", "重庆卫视", "贵州卫视", "云南卫视", "天津卫视", "安徽卫视",
        "山东卫视", "辽宁卫视", "黑龙江卫视", "吉林卫视", "内蒙古卫视", "宁夏卫视", "山西卫视", "陕西卫视", "甘肃卫视", "青海卫视",
        "新疆卫视", "西藏卫视", "三沙卫视", "兵团卫视", "延边卫视", "安多卫视", "康巴卫视", "农林卫视", "山东教育卫视",
        "中国教育1台", "中国教育2台", "中国教育3台", "中国教育4台", "早期教育"
    ],
    "数字频道": [
        "CHC动作电影", "CHC家庭影院", "CHC影迷电影", "淘电影", "淘精彩", "淘剧场", "淘4K", "淘娱乐", "淘BABY", "淘萌宠", "重温经典",
        "星空卫视", "CHANNEL[V]", "凤凰卫视中文台", "凤凰卫视资讯台", "凤凰卫视香港台", "凤凰卫视电影台", "求索纪录", "求索科学",
        "求索生活", "求索动物", "纪实人文", "金鹰纪实", "纪实科教", "睛彩青少", "睛彩竞技", "睛彩篮球", "睛彩广场舞", "魅力足球", "五星体育",
        "劲爆体育", "快乐垂钓", "茶频道", "先锋乒羽", "天元围棋", "汽摩", "梨园频道", "文物宝库", "武术世界", "哒啵赛事", "哒啵电竞", "黑莓电影", "黑莓动画", 
        "乐游", "生活时尚", "都市剧场", "欢笑剧场", "游戏风云", "金色学堂", "动漫秀场", "新动漫", "卡酷少儿", "金鹰卡通", "优漫卡通", "哈哈炫动", "嘉佳卡通", 
        "中国交通", "中国天气", "华数4K", "华数星影", "华数动作影院", "华数喜剧影院", "华数家庭影院", "华数经典电影", "华数热播剧场", "华数碟战剧场",
        "华数军旅剧场", "华数城市剧场", "华数武侠剧场", "华数古装剧场", "华数魅力时尚", "华数少儿动画", "华数动画"
    ],
    "安徽": [
       "安徽经济生活","安徽公共频道","安徽国际频道","安徽农业科教","安徽影视频道","安徽综艺体育","安庆经济生活","安庆新闻综合","蚌埠生活频道","蚌埠新闻综合","亳州农村频道",
        "亳州综合频道","池州文教生活","池州新闻综合","滁州公共频道","滁州科教频道","滁州新闻综合","枞阳电视台","繁昌新闻综合","肥西新闻综合","阜南新闻综合","阜阳都市文艺",
        "阜阳教育频道","阜阳生活频道","阜阳新闻综合","固镇新闻综合","广德生活频道","广德新闻综合","合肥新闻频道","淮北经济生活","淮北新闻综合","淮南民生频道","淮南新闻综合",
        "黄山区融媒","黄山文旅频道","黄山新闻综合","徽州新闻频道","霍邱新闻综合","霍山综合频道","界首综合频道","金寨综合频道","旌德新闻综合","郎溪新闻频道","利辛新闻综合",
        "临泉新闻频道","六安社会生活","六安综合频道","马鞍山科教生活","马鞍山新闻综合","蒙城新闻频道","南陵新闻综合","宁国新闻综合","祁门综合频道","潜山综合频道",
       "歙县综合频道","寿县新闻综合","泗县新闻频道","宿州公共频道","宿州科教频道","宿州新闻综合","濉溪新闻频道","太湖新闻综合","桐城综合频道","铜陵教育科技","铜陵新闻综合",
        "屯溪融媒频道","湾沚综合频道","涡阳新闻综合","无为新闻频道","芜湖生活频道","芜湖新闻综合","五河新闻综合","萧县新闻综合","休宁新闻综合","宣城文旅生活","宣城综合频道",
        "黟县新闻综合","义安新闻综合",
    ],
    "湖北": [
        "湖北公共新闻", "湖北经视频道", "湖北综合频道", "湖北垄上频道", "湖北影视频道", "湖北生活频道", "湖北教育频道", "武汉新闻综合", "武汉电视剧", "武汉科技生活",
        "武汉文体频道", "武汉教育频道", "阳新综合", "房县综合", "蔡甸综合",
    ],#任意添加，与仓库中rtp/省份运营商.txt内频道一致即可，或在下方频道名映射中改名
}

# ===== 映射（别名 -> 标准名） =====
CHANNEL_MAPPING = {
    "CCTV1": ["CCTV-1", "CCTV-1 HD", "CCTV1 HD", "CCTV-1综合"],
    "CCTV2": ["CCTV-2", "CCTV-2 HD", "CCTV2 HD", "CCTV-2财经"],
    "CCTV3": ["CCTV-3", "CCTV-3 HD", "CCTV3 HD", "CCTV-3综艺"],
    "CCTV4": ["CCTV-4", "CCTV-4 HD", "CCTV4 HD", "CCTV-4中文国际"],
    "CCTV4欧洲": ["CCTV-4欧洲", "CCTV-4欧洲", "CCTV4欧洲 HD", "CCTV-4 欧洲", "CCTV-4中文国际欧洲", "CCTV4中文欧洲"],
    "CCTV4美洲": ["CCTV-4美洲", "CCTV-4北美", "CCTV4美洲 HD", "CCTV-4 美洲", "CCTV-4中文国际美洲", "CCTV4中文美洲"],
    "CCTV5": ["CCTV-5", "CCTV-5 HD", "CCTV5 HD", "CCTV-5体育"],
    "CCTV5+": ["CCTV-5+", "CCTV-5+ HD", "CCTV5+ HD", "CCTV-5+体育赛事"],
    "CCTV6": ["CCTV-6", "CCTV-6 HD", "CCTV6 HD", "CCTV-6电影"],
    "CCTV7": ["CCTV-7", "CCTV-7 HD", "CCTV7 HD", "CCTV-7国防军事"],
    "CCTV8": ["CCTV-8", "CCTV-8 HD", "CCTV8 HD", "CCTV-8电视剧"],
    "CCTV9": ["CCTV-9", "CCTV-9 HD", "CCTV9 HD", "CCTV-9纪录"],
    "CCTV10": ["CCTV-10", "CCTV-10 HD", "CCTV10 HD", "CCTV-10科教"],
    "CCTV11": ["CCTV-11", "CCTV-11 HD", "CCTV11 HD", "CCTV-11戏曲"],
    "CCTV12": ["CCTV-12", "CCTV-12 HD", "CCTV12 HD", "CCTV-12社会与法"],
    "CCTV13": ["CCTV-13", "CCTV-13 HD", "CCTV13 HD", "CCTV-13新闻"],
    "CCTV14": ["CCTV-14", "CCTV-14 HD", "CCTV14 HD", "CCTV-14少儿"],
    "CCTV15": ["CCTV-15", "CCTV-15 HD", "CCTV15 HD", "CCTV-15音乐"],
    "CCTV16": ["CCTV-16", "CCTV-16 HD", "CCTV-16 4K", "CCTV-16奥林匹克", "CCTV16 4K", "CCTV-16奥林匹克4K"],
    "CCTV17": ["CCTV-17", "CCTV-17 HD", "CCTV17 HD", "CCTV-17农业农村"],
    "CCTV4K": ["CCTV4K超高清", "CCTV-4K超高清", "CCTV-4K 超高清", "CCTV 4K"],
    "CCTV8K": ["CCTV8K超高清", "CCTV-8K超高清", "CCTV-8K 超高清", "CCTV 8K"],
    "兵器科技": ["CCTV-兵器科技", "CCTV兵器科技"],
    "风云音乐": ["CCTV-风云音乐", "CCTV风云音乐"],
    "第一剧场": ["CCTV-第一剧场", "CCTV第一剧场"],
    "风云足球": ["CCTV-风云足球", "CCTV风云足球"],
    "风云剧场": ["CCTV-风云剧场", "CCTV风云剧场"],
    "怀旧剧场": ["CCTV-怀旧剧场", "CCTV怀旧剧场"],
    "女性时尚": ["CCTV-女性时尚", "CCTV女性时尚"],
    "世界地理": ["CCTV-世界地理", "CCTV世界地理"],
    "央视台球": ["CCTV-央视台球", "CCTV央视台球"],
    "高尔夫网球": ["CCTV-高尔夫网球", "CCTV高尔夫网球", "CCTV央视高网", "CCTV-高尔夫·网球", "央视高网"],
    "央视文化精品": ["CCTV-央视文化精品", "CCTV央视文化精品", "CCTV文化精品", "CCTV-文化精品", "文化精品"],
    "卫生健康": ["CCTV-卫生健康", "CCTV卫生健康"],
    "电视指南": ["CCTV-电视指南", "CCTV电视指南"],
    "农林卫视": ["陕西农林卫视"],
    "三沙卫视": ["海南三沙卫视"],
    "兵团卫视": ["新疆兵团卫视"],
    "延边卫视": ["吉林延边卫视"],
    "安多卫视": ["青海安多卫视"],
    "康巴卫视": ["四川康巴卫视"],
    "山东教育卫视": ["山东教育"],
    "中国教育1台": ["CETV1", "中国教育一台", "中国教育1", "CETV-1 综合教育", "CETV-1"],
    "中国教育2台": ["CETV2", "中国教育二台", "中国教育2", "CETV-2 空中课堂", "CETV-2"],
    "中国教育3台": ["CETV3", "中国教育三台", "中国教育3", "CETV-3 教育服务", "CETV-3"],
    "中国教育4台": ["CETV4", "中国教育四台", "中国教育4", "CETV-4 职业教育", "CETV-4"],
    "早期教育": ["中国教育5台", "中国教育五台", "CETV早期教育", "华电早期教育", "CETV 早期教育"],
    "湖南卫视": ["湖南卫视4K"],
    "北京卫视": ["北京卫视4K"],
    "东方卫视": ["东方卫视4K"],
    "广东卫视": ["广东卫视4K"],
    "深圳卫视": ["深圳卫视4K"],
    "山东卫视": ["山东卫视4K"],
    "四川卫视": ["四川卫视4K"],
    "浙江卫视": ["浙江卫视4K"],
    "CHC影迷电影": ["CHC高清电影", "CHC-影迷电影", "影迷电影", "chc高清电影"],
    "淘电影": ["IPTV淘电影", "北京IPTV淘电影", "北京淘电影"],
    "淘精彩": ["IPTV淘精彩", "北京IPTV淘精彩", "北京淘精彩"],
    "淘剧场": ["IPTV淘剧场", "北京IPTV淘剧场", "北京淘剧场"],
    "淘4K": ["IPTV淘4K", "北京IPTV4K超清", "北京淘4K", "淘4K", "淘 4K"],
    "淘娱乐": ["IPTV淘娱乐", "北京IPTV淘娱乐", "北京淘娱乐"],
    "淘BABY": ["IPTV淘BABY", "北京IPTV淘BABY", "北京淘BABY", "IPTV淘baby", "北京IPTV淘baby", "北京淘baby"],
    "淘萌宠": ["IPTV淘萌宠", "北京IPTV萌宠TV", "北京淘萌宠"],
    "魅力足球": ["上海魅力足球"],
    "睛彩青少": ["睛彩羽毛球"],
    "求索纪录": ["求索记录", "求索纪录4K", "求索记录4K", "求索纪录 4K", "求索记录 4K"],
    "金鹰纪实": ["湖南金鹰纪实", "金鹰记实"],
    "纪实科教": ["北京纪实科教", "BRTV纪实科教", "纪实科教8K"],
    "星空卫视": ["星空衛視", "星空衛视", "星空卫視"],
    "CHANNEL[V]": ["CHANNEL-V", "Channel[V]"],
    "凤凰卫视中文台": ["凤凰中文", "凤凰中文台", "凤凰卫视中文", "凤凰卫视"],
    "凤凰卫视香港台": ["凤凰香港台", "凤凰卫视香港", "凤凰香港"],
    "凤凰卫视资讯台": ["凤凰资讯", "凤凰资讯台", "凤凰咨询", "凤凰咨询台", "凤凰卫视咨询台", "凤凰卫视资讯", "凤凰卫视咨询"],
    "凤凰卫视电影台": ["凤凰电影", "凤凰电影台", "凤凰卫视电影", "鳳凰衛視電影台", " 凤凰电影"],
    "茶频道": ["湖南茶频道"],
    "快乐垂钓": ["湖南快乐垂钓"],
    "先锋乒羽": ["湖南先锋乒羽"],
    "天元围棋": ["天元围棋频道"],
    "汽摩": ["重庆汽摩", "汽摩频道", "重庆汽摩频道"],
    "梨园频道": ["河南梨园频道", "梨园", "河南梨园"],
    "文物宝库": ["河南文物宝库"],
    "武术世界": ["河南武术世界"],
    "乐游": ["乐游频道", "上海乐游频道", "乐游纪实", "SiTV乐游频道", "SiTV 乐游频道"],
    "欢笑剧场": ["上海欢笑剧场4K", "欢笑剧场 4K", "欢笑剧场4K", "上海欢笑剧场"],
    "生活时尚": ["生活时尚4K", "SiTV生活时尚", "上海生活时尚"],
    "都市剧场": ["都市剧场4K", "SiTV都市剧场", "上海都市剧场"],
    "游戏风云": ["游戏风云4K", "SiTV游戏风云", "上海游戏风云"],
    "金色学堂": ["金色学堂4K", "SiTV金色学堂", "上海金色学堂"],
    "动漫秀场": ["动漫秀场4K", "SiTV动漫秀场", "上海动漫秀场"],
    "卡酷少儿": ["北京KAKU少儿", "BRTV卡酷少儿", "北京卡酷少儿", "卡酷动画"],
    "哈哈炫动": ["炫动卡通", "上海哈哈炫动"],
    "优漫卡通": ["江苏优漫卡通", "优漫漫画"],
    "金鹰卡通": ["湖南金鹰卡通"],
    "中国交通": ["中国交通频道"],
    "中国天气": ["中国天气频道"],
    "华数4K": ["华数低于4K", "华数4K电影", "华数爱上4K"],
}#格式为"频道分类中的标准名": ["rtp/中的名字"],

# ===============================
def get_run_count():
    if os.path.exists(COUNTER_FILE):
        try:
            return int(open(COUNTER_FILE, "r", encoding="utf-8").read().strip() or "0")
        except Exception:
            return 0
    return 0

def save_run_count(count):
    try:
        with open(COUNTER_FILE, "w", encoding="utf-8") as f:
            f.write(str(count))
    except Exception as e:
        print(f"⚠️ 写计数文件失败：{e}")


def fetch_with_retry(url, headers=None, timeout=REQUEST_TIMEOUT, tries=MAX_RETRIES, params=None):
    """带重试的 GET；HTTP 4xx/5xx 和超时都会抛异常，避免静默吞掉错误。"""
    last_error = None
    for attempt in range(1, tries + 1):
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=timeout)
            if resp.status_code >= 400:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
            return resp
        except Exception as exc:
            last_error = exc
            print(f"⚠️ 请求失败（{attempt}/{tries}）：{url} -> {exc}")
            if attempt < tries:
                time.sleep(RETRY_SLEEP)
    raise RuntimeError(f"请求失败，已重试 {tries} 次：{url}") from last_error


IP_RE = re.compile(r"^(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)$")


def row_to_ip_port(row):
    """兼容 FOFA fields=ip,host,port 及默认 host,ip,port 两种列顺序。"""
    if not isinstance(row, (list, tuple)) or len(row) < 2:
        return None
    ip = None
    port = None
    for cell in row:
        text = str(cell or "").strip()
        if not text:
            continue
        if ip is None and IP_RE.match(text.split("/")[0]):
            ip = text.split("/")[0]
        elif port is None and text.isdigit() and 1 <= int(text) <= 65535:
            port = text
    if ip is None:
        for cell in row:
            text = str(cell or "").strip().replace("https://", "").replace("http://", "")
            host = text.split("/")[0].split(":")[0]
            if host and "." in host:
                ip = host
                break
    if ip is None:
        return None
    if port is None:
        for cell in row:
            text = str(cell or "").strip()
            if ":" in text:
                tail = text.rsplit(":", 1)[-1]
                if tail.isdigit():
                    port = tail
                    break
    return f"{ip}:{port}" if port else ip


def fetch_fofa_ips():
    """优先走 FOFA 官方 API；没有配置凭据时退回旧网页解析并给出明确提示。"""
    all_ips = set()

    if FOFA_EMAIL and FOFA_KEY:
        print(f"🔑 使用 FOFA 官方 API（{FOFA_EMAIL}），每页 {FOFA_PAGE_SIZE} 条，最多 {FOFA_MAX_PAGES} 页")
        for page in range(1, FOFA_MAX_PAGES + 1):
            params = {
                "email": FOFA_EMAIL,
                "key": FOFA_KEY,
                "qbase64": FOFA_QUERY_B64,
                "fields": "ip,host,port",
                "size": FOFA_PAGE_SIZE,
                "page": page,
            }
            r = fetch_with_retry(FOFA_API_URL, headers=HEADERS, params=params, timeout=REQUEST_TIMEOUT)
            try:
                data = r.json()
            except Exception as exc:
                raise RuntimeError(f"FOFA API 返回的不是 JSON：{r.text[:200]}") from exc
            if data.get("error"):
                raise RuntimeError(f"FOFA API 错误：{data.get('errmsg') or data}")
            results = data.get("results") or []
            before = len(all_ips)
            for row in results:
                item = row_to_ip_port(row)
                if item:
                    all_ips.add(item)
            print(f"📄 第 {page} 页：返回 {len(results)} 条，新增 {len(all_ips) - before} 条，累计 {len(all_ips)} 条")
            if len(results) < FOFA_PAGE_SIZE:
                break
            time.sleep(1)
        if not all_ips:
            raise RuntimeError("FOFA API 返回成功但没有解析到任何 IP，请检查查询语法和账号权限")
        return all_ips

    raise RuntimeError("未配置 FOFA_EMAIL / FOFA_KEY，请使用免费列表模式")


# ===============================
# 免费公开列表（无需 FOFA 账号）
def is_public_ip_port(text):
    m = re.match(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3}):(\d{1,5})$", text.strip())
    if not m:
        return False
    a, b, c, d, port = map(int, m.groups())
    if max(a, b, c, d) > 255 or not (1 <= port <= 65535):
        return False
    if a in (0, 10, 127) or a >= 224:
        return False
    if a == 192 and b == 168:
        return False
    if a == 172 and 16 <= b <= 31:
        return False
    if a == 169 and b == 254:
        return False
    if a == 100 and 64 <= b <= 127:
        return False
    return True


def parse_free_ip_file(text):
    ips = set()
    for line in text.splitlines():
        line = line.strip().lstrip("\ufeff").strip()
        if not line or line.startswith("#"):
            continue
        item = line.split()[0].split("$")[0].split(",")[0].strip()
        if is_public_ip_port(item):
            ips.add(item)
    return ips


def parse_inline_tag_file(text):
    """解析 ip:port$省份运营商 格式，返回 {输出文件名: set(ip:port)}。"""
    result = {}
    for line in text.splitlines():
        line = line.strip().lstrip("\ufeff").strip()
        if not line or line.startswith("#") or "$" not in line:
            continue
        addr, tag = line.split("$", 1)
        addr = addr.strip()
        tag = tag.strip()
        if not tag or not is_public_ip_port(addr):
            continue
        out_name = re.sub(r"[^\w\u4e00-\u9fff]", "", tag) + ".txt"
        result.setdefault(out_name, set()).add(addr)
    return result


def fetch_free_ip_lists():
    """从公开仓库拉取按省份/运营商分类的 udpxy ip:port 列表。"""
    result = {}
    for src in FREE_IP_SOURCES:
        print(f"🌐 读取免费源目录：{src['api']}")
        try:
            r = fetch_with_retry(
                src["api"],
                headers={**HEADERS, "Accept": "application/vnd.github+json"},
                timeout=REQUEST_TIMEOUT,
            )
            entries = r.json()
        except Exception as exc:
            print(f"⚠️ 免费源目录读取失败，跳过：{src['api']} -> {exc}")
            continue
        if not isinstance(entries, list):
            print(f"⚠️ 免费源目录返回异常，跳过：{str(entries)[:200]}")
            continue

        names = set(src.get("names", []))
        suffix = src.get("suffix", "\0")
        files = [e for e in entries
                 if e.get("type") == "file"
                 and (e.get("name") in names or e.get("name", "").endswith(suffix))]
        if FREE_MAX_FILES and src.get("mode") == "filename":
            files = files[:FREE_MAX_FILES]
        print(f"📚 发现 {len(files)} 个文件（{src.get('mode', 'filename')}）")
        if not files:
            continue

        def grab(entry):
            name = entry["name"]
            raw = entry.get("download_url") or src["raw"].format(name=quote(name))
            resp = fetch_with_retry(raw, headers=HEADERS, timeout=REQUEST_TIMEOUT, tries=2)
            return name, resp.text

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            futures = {ex.submit(grab, e): e["name"] for e in files}
            for fut in concurrent.futures.as_completed(futures):
                name = futures[fut]
                try:
                    _, text = fut.result()
                except Exception as exc:
                    print(f"⚠️ 读取 {name} 失败：{exc}")
                    continue
                if src.get("mode") == "inline_tag":
                    parsed = parse_inline_tag_file(text)
                else:
                    ips = parse_free_ip_file(text)
                    parsed = {name[:-len(suffix)] + ".txt": ips} if ips else {}
                for out_name, ips in parsed.items():
                    result.setdefault(out_name, set()).update(ips)
                    print(f"  {out_name}: {len(ips)} 条")
    if not result:
        raise RuntimeError("所有免费源均不可用，未获取到任何 IP")
    return result

# ===============================
def get_isp_from_api(data):
    isp_raw = (data.get("isp") or "").lower()

    if "telecom" in isp_raw or "ct" in isp_raw or "chinatelecom" in isp_raw:
        return "电信"
    elif "unicom" in isp_raw or "cu" in isp_raw or "chinaunicom" in isp_raw:
        return "联通"
    elif "mobile" in isp_raw or "cm" in isp_raw or "chinamobile" in isp_raw:
        return "移动"

    return "未知"


def get_isp_by_regex(ip):
    if re.match(r"^(1[0-9]{2}|2[0-3]{2}|42|43|58|59|60|61|110|111|112|113|114|115|116|117|118|119|120|121|122|123|124|125|126|127|175|180|182|183|184|185|186|187|188|189|223)\.", ip):
        return "电信"

    elif re.match(r"^(42|43|58|59|60|61|110|111|112|113|114|115|116|117|118|119|120|121|122|123|124|125|126|127|175|180|182|183|184|185|186|187|188|189|223)\.", ip):
        return "联通"

    elif re.match(r"^(223|36|37|38|39|100|101|102|103|104|105|106|107|108|109|134|135|136|137|138|139|150|151|152|157|158|159|170|178|182|183|184|187|188|189)\.", ip):
        return "移动"

    return "未知"


# ===============================
# 第一阶段
def first_stage():
    os.makedirs(IP_DIR, exist_ok=True)

    if not (FOFA_EMAIL and FOFA_KEY):
        per_file = fetch_free_ip_lists()
        count = get_run_count() + 1
        total_new = 0
        for filename, ip_set in per_file.items():
            path = os.path.join(IP_DIR, filename)
            existing = set()
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    existing = {ln.strip() for ln in f if ln.strip() and not ln.startswith("#")}
            merged = sorted(existing | ip_set)
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(merged) + "\n")
            total_new += len(ip_set - existing)
            print(f"{path} 合并后 {len(merged)} 条（新增 {len(ip_set - existing)}）")
        save_run_count(count)
        print(f"✅ 第一阶段完成（免费列表模式），新增 {total_new} 条，当前轮次：{count}")
        return count

    all_ips = fetch_fofa_ips()
    print(f"📡 本轮获取到 {len(all_ips)} 个候选地址")

    province_isp_dict = {}

    for ip_port in all_ips:
        try:
            host = ip_port.split(":")[0]

            is_ip = re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host)

            if not is_ip:
                try:
                    resolved_ip = socket.gethostbyname(host)
                    print(f"🌐 域名解析成功: {host} → {resolved_ip}")
                    ip = resolved_ip
                except Exception:
                    print(f"❌ 域名解析失败，跳过：{ip_port}")
                    continue
            else:
                ip = host

            res = fetch_with_retry(f"http://ip-api.com/json/{ip}?lang=zh-CN", timeout=10, tries=2)
            data = res.json()

            province = data.get("regionName", "未知")
            isp = get_isp_from_api(data)

            if isp == "未知":
                isp = get_isp_by_regex(ip)

            if isp == "未知":
                print(f"⚠️ 无法判断运营商，跳过：{ip_port}")
                continue

            fname = f"{province}{isp}.txt"
            province_isp_dict.setdefault(fname, set()).add(ip_port)

        except Exception as e:
            print(f"⚠️ 解析 {ip_port} 出错：{e}")
            continue

    count = get_run_count() + 1

    for filename, ip_set in province_isp_dict.items():
        path = os.path.join(IP_DIR, filename)
        try:
            with open(path, "a", encoding="utf-8") as f:
                for ip_port in sorted(ip_set):
                    f.write(ip_port + "\n")
            print(f"{path} 已追加写入 {len(ip_set)} 个 IP")
        except Exception as e:
            print(f"❌ 写入 {path} 失败：{e}")

    save_run_count(count)
    print(f"✅ 第一阶段完成，当前轮次：{count}")
    return count


# ===============================
# 第二阶段
def second_stage():
    print("🔔 第二阶段触发：生成 zubo.txt")
    if not os.path.exists(IP_DIR):
        print("⚠️ ip 目录不存在，跳过第二阶段")
        return

    combined_lines = []

    if not os.path.exists(RTP_DIR):
        print("⚠️ rtp 目录不存在，无法进行第二阶段组合，跳过")
        return

    for ip_file in os.listdir(IP_DIR):
        if not ip_file.endswith(".txt"):
            continue

        ip_path = os.path.join(IP_DIR, ip_file)
        rtp_path = os.path.join(RTP_DIR, ip_file)

        if not os.path.exists(rtp_path):
            continue

        try:
            with open(ip_path, encoding="utf-8") as f1, open(rtp_path, encoding="utf-8") as f2:
                ip_lines = [x.strip() for x in f1 if x.strip()]
                rtp_lines = [x.strip() for x in f2 if x.strip()]
        except Exception as e:
            print(f"⚠️ 文件读取失败：{e}")
            continue

        if not ip_lines or not rtp_lines:
            continue

        for ip_port in ip_lines:
            for rtp_line in rtp_lines:
                if "," not in rtp_line:
                    continue

                ch_name, rtp_url = rtp_line.split(",", 1)

                if "rtp://" in rtp_url:
                    part = rtp_url.split("rtp://", 1)[1]
                    combined_lines.append(f"{ch_name},http://{ip_port}/rtp/{part}")

                elif "udp://" in rtp_url:
                    part = rtp_url.split("udp://", 1)[1]
                    combined_lines.append(f"{ch_name},http://{ip_port}/udp/{part}")

    # 去重
    unique = {}
    for line in combined_lines:
        url_part = line.split(",", 1)[1]
        if url_part not in unique:
            unique[url_part] = line

    if not unique:
        # 本次没拿到可用组合时保留上一版 zubo.txt，避免 IPTV.txt 被清空
        if os.path.exists(ZUBO_FILE):
            print("⚠️ 本次没有生成任何组合记录，保留已有 zubo.txt")
        else:
            print("⚠️ 本次没有生成任何组合记录，zubo.txt 仍不存在")
        return

    try:
        with open(ZUBO_FILE, "w", encoding="utf-8") as f:
            for line in unique.values():
                f.write(line + "\n")
        print(f"🎯 第二阶段完成，写入 {len(unique)} 条记录")
    except Exception as e:
        print(f"❌ 写文件失败：{e}")


# ===============================
# 第三阶段
def third_stage():
    print("🧩 第三阶段：多线程检测代表频道生成 IPTV.txt 并写回可用 IP 到 ip/目录（覆盖）")

    beijing_now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
    disclaimer_url = "https://txmov2.a.kwimgs.com/bs3/video-hls/5230086603510673905_hlsb.m3u8?pkey=AAUyMbVkU7WkimubgX0RPM_gxiBDBZ0O6NjXg8fqHAfjVU3xFbWk1Mq_dhogP1fSZfTuxFuTTP4Q9geCGPwtGGOxQWCeEZMzc8A0cmLTyXrZZWUeTZQtSukPK5Y5UyZPBuM"

    if not os.path.exists(ZUBO_FILE):
        # 没有可用组合时也要刷新 IPTV.txt 的时间戳，避免文件长期不变
        print("⚠️ zubo.txt 不存在，本次只刷新 IPTV.txt 时间戳")
        try:
            with open(IPTV_FILE, "w", encoding="utf-8") as f:
                f.write(f"更新时间: {beijing_now}（北京时间）\n\n")
                f.write("更新时间,#genre#\n")
                f.write(f"{beijing_now},{disclaimer_url}\n\n")
                for category in CHANNEL_CATEGORIES:
                    f.write(f"{category},#genre#\n\n")
            print("🎯 IPTV.txt 时间戳已刷新（无可用频道）")
        except Exception as e:
            print(f"❌ 写 IPTV.txt 失败：{e}")
        return

    def check_stream(url, timeout=5):
        try:
            result = subprocess.run(
                ["ffprobe", "-v", "error", "-show_streams", "-i", url],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout + 2
            )
            return b"codec_type" in result.stdout
        except Exception:
            return False

    # 别名映射
    alias_map = {}
    for main_name, aliases in CHANNEL_MAPPING.items():
        for alias in aliases:
            alias_map[alias] = main_name

    # 读取现有 ip 文件，建立 ip_port -> operator 映射
    ip_info = {}
    if os.path.exists(IP_DIR):
        for fname in os.listdir(IP_DIR):
            if not fname.endswith(".txt"):
                continue
            province_operator = fname.replace(".txt", "")
            try:
                with open(os.path.join(IP_DIR, fname), encoding="utf-8") as f:
                    for line in f:
                        ip_port = line.strip()
                        if ip_port:
                            ip_info[ip_port] = province_operator
            except Exception as e:
                print(f"⚠️ 读取 {fname} 失败：{e}")

    # 读取 zubo.txt 并按 ip:port 分组
    groups = {}
    with open(ZUBO_FILE, encoding="utf-8") as f:
        for line in f:
            if "," not in line:
                continue

            ch_name, url = line.strip().split(",", 1)
            ch_main = alias_map.get(ch_name, ch_name)
            m = re.match(r"http://([^/]+)/", url)
            if not m:
                continue

            ip_port = m.group(1)

            groups.setdefault(ip_port, []).append((ch_main, url))

    # 选择代表频道并检测
    def detect_ip(ip_port, entries):
        rep_channels = [u for c, u in entries if c == "CCTV1"]
        if not rep_channels and entries:
            rep_channels = [entries[0][1]]
        playable = any(check_stream(u) for u in rep_channels)
        return ip_port, playable

    print(f"🚀 启动多线程检测（共 {len(groups)} 个 IP）...")
    playable_ips = set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(detect_ip, ip, chs): ip for ip, chs in groups.items()}
        for future in concurrent.futures.as_completed(futures):
            try:
                ip_port, ok = future.result()
            except Exception as e:
                print(f"⚠️ 线程检测返回异常：{e}")
                continue
            if ok:
                playable_ips.add(ip_port)

    print(f"✅ 检测完成，可播放 IP 共 {len(playable_ips)} 个")

    valid_lines = []
    seen = set()
    operator_playable_ips = {}

    for ip_port in playable_ips:
        operator = ip_info.get(ip_port, "未知")

        for c, u in groups.get(ip_port, []):
            key = f"{c},{u}"
            if key not in seen:
                seen.add(key)
                valid_lines.append(f"{c},{u}${operator}")

                operator_playable_ips.setdefault(operator, set()).add(ip_port)

    for operator, ip_set in operator_playable_ips.items():
        target_file = os.path.join(IP_DIR, operator + ".txt")
        try:
            with open(target_file, "w", encoding="utf-8") as wf:
                for ip_p in sorted(ip_set):
                    wf.write(ip_p + "\n")
            print(f"📥 写回 {target_file}，共 {len(ip_set)} 个可用地址")
        except Exception as e:
            print(f"❌ 写回 {target_file} 失败：{e}")

    # 写 IPTV.txt（包含更新时间与分类）
    try:
        with open(IPTV_FILE, "w", encoding="utf-8") as f:
            f.write(f"更新时间: {beijing_now}（北京时间）\n\n")
            f.write("更新时间,#genre#\n")
            f.write(f"{beijing_now},{disclaimer_url}\n\n")

            for category, ch_list in CHANNEL_CATEGORIES.items():
                f.write(f"{category},#genre#\n")
                for ch in ch_list:
                    for line in valid_lines:
                        name = line.split(",", 1)[0]
                        if name == ch:
                            f.write(line + "\n")
                f.write("\n")
        print(f"🎯 IPTV.txt 生成完成，共 {len(valid_lines)} 条频道")
    except Exception as e:
        print(f"❌ 写 IPTV.txt 失败：{e}")

# 推送统一由 GitHub Actions 工作流负责，脚本内不再执行 git 操作

# ===============================
# 主执行逻辑
if __name__ == "__main__":
    # 确保目录存在
    os.makedirs(IP_DIR, exist_ok=True)
    os.makedirs(RTP_DIR, exist_ok=True)

    try:
        run_count = first_stage()
    except Exception as exc:
        print(f"❌ 第一阶段失败，终止运行：{exc}", flush=True)
        if FOFA_ALLOW_EMPTY:
            print("⚠️ FOFA_ALLOW_EMPTY=1，本次跳过更新，不写计数、不推送", flush=True)
            sys.exit(0)
        sys.exit(1)

    # 每次运行都重新生成 zubo.txt 和 IPTV.txt，不再按轮次跳过
    second_stage()
    third_stage()

    print("✅ 脚本执行完成，推送交给 GitHub Actions 工作流")
