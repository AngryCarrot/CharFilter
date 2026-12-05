import csv
import json
import os
from datetime import datetime
from typing import List, Optional

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

app = FastAPI(title="汉字筛选服务", description="按照条件筛选常用汉字并展示基本信息")

# 允许跨域访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 静态文件目录
app.mount("/static", StaticFiles(directory="static"), name="static")


class CharInfo(BaseModel):
    """汉字信息模型"""

    char: str
    pinyin: List[str] = []
    strokes: int = 0
    radicals: str = ""
    tone: Optional[int] = None  # 声调: 1-阴平, 2-阳平, 3-上声, 4-去声, 0-轻声
    initial: Optional[str] = None  # 声母
    final: Optional[str] = None  # 韵母
    initial_group: Optional[str] = None  # 声母组别
    final_group: Optional[str] = None  # 韵母组别
    frequency: int = 0
    structure: str = ""
    explanations: List[str] = []
    wuxing: Optional[str] = None  # 五行属性: 金/木/水/火/土
    excluded: bool = False  # 是否在排除列表(data/exclude.txt)中


# 全局缓存
_base_data_cache = None
_detail_data_cache = None
_poetry_cache = None
_wuxing_cache = None
_final_group_map_cache = None
_initial_group_map_cache = None

# 排除字文件路径 (每行一个汉字)
EXCLUDE_FILE = os.path.join(os.path.dirname(__file__), "data", "exclude.txt")


def load_json_data():
    """加载JSON数据（带缓存）"""
    global _base_data_cache, _detail_data_cache

    # 如果已缓存，直接返回
    if _base_data_cache is not None and _detail_data_cache is not None:
        return _base_data_cache, _detail_data_cache

    base_dir = os.path.dirname(__file__)
    data_dir = os.path.join(
        base_dir, "data", "chinese-dictionary", "character", "common"
    )

    print(f"开始加载数据文件...")
    print(f"数据目录: {data_dir}")

    # 加载基础信息 (JSON Lines格式 - 每行一个JSON对象)
    base_data = []
    base_file = os.path.join(data_dir, "char_common_base.json")
    print(f"加载基础数据: {base_file}")

    with open(base_file, "r", encoding="utf-8") as f:
        content = f.read()
        # 尝试作为JSON数组解析
        try:
            # 如果是标准JSON数组格式
            import re

            # 查找所有的JSON对象
            objects = re.findall(r"\{[^{}]*\}", content)
            for obj_str in objects:
                try:
                    base_data.append(json.loads(obj_str))
                except json.JSONDecodeError:
                    continue
        except Exception as e:
            print(f"解析基础数据出错: {e}")
            # 回退到逐行解析
            for line in content.split("\n"):
                line = line.strip()
                if line:
                    try:
                        base_data.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue

    print(f"基础数据加载完成，共 {len(base_data)} 条记录")

    # 加载详细信息 (JSON Lines格式 - 每行一个JSON对象)
    detail_data = []
    detail_file = os.path.join(data_dir, "char_common_detail.json")
    print(f"加载详细数据: {detail_file}")

    with open(detail_file, "r", encoding="utf-8") as f:
        content = f.read()
        # 尝试作为JSON数组解析
        try:
            import re

            # 查找所有的JSON对象（处理嵌套的大括号）
            # 使用更智能的解析方法
            depth = 0
            start = 0
            for i, char in enumerate(content):
                if char == "{":
                    if depth == 0:
                        start = i
                    depth += 1
                elif char == "}":
                    depth -= 1
                    if depth == 0:
                        obj_str = content[start : i + 1]
                        try:
                            detail_data.append(json.loads(obj_str))
                        except json.JSONDecodeError as e:
                            print(f"警告: 解析详细数据对象失败: {e}")
        except Exception as e:
            print(f"解析详细数据出错: {e}")

    print(f"详细数据加载完成，共 {len(detail_data)} 条记录")

    # 缓存数据
    _base_data_cache = base_data
    _detail_data_cache = detail_data

    return base_data, detail_data


def load_wuxing_data() -> dict:
    """加载五行信息CSV（带缓存），返回 汉字 -> 五行 的映射字典"""
    global _wuxing_cache

    # 如果已缓存，直接返回
    if _wuxing_cache is not None:
        return _wuxing_cache

    base_dir = os.path.dirname(__file__)
    csv_file = os.path.join(base_dir, "data", "五行信息.csv")

    wuxing_map = {}
    print(f"加载五行数据: {csv_file}")

    if not os.path.exists(csv_file):
        print(f"警告: 五行数据文件不存在: {csv_file}")
        _wuxing_cache = wuxing_map
        return wuxing_map

    try:
        with open(csv_file, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                word = (row.get("word") or "").strip()
                wuxing = (row.get("wuxing") or "").strip()
                # "-" 表示数据缺失，不视为有效五行
                if word and wuxing and wuxing != "-":
                    wuxing_map[word] = wuxing
    except Exception as e:
        print(f"加载五行数据出错: {e}")
        _wuxing_cache = wuxing_map
        return wuxing_map

    _wuxing_cache = wuxing_map
    print(f"五行数据加载完成，共 {len(wuxing_map)} 个汉字")
    return wuxing_map


def load_excluded_entries() -> dict:
    """加载排除字条目（每行格式：汉字,删除时间；兼容仅汉字一列的旧格式）"""
    if not os.path.exists(EXCLUDE_FILE):
        return {}

    entries = {}
    try:
        with open(EXCLUDE_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                char, _, deleted_at = line.partition(",")
                char = char.strip()
                deleted_at = deleted_at.strip()
                # 跳过表头
                if char in ("汉字", "char", "word"):
                    continue
                if char:
                    entries[char] = deleted_at
    except Exception as e:
        print(f"加载排除字数据出错: {e}")
    return entries


def load_excluded_chars() -> set:
    """加载排除字集合（每行一个汉字）"""
    return set(load_excluded_entries().keys())


def save_excluded_entries(entries: dict) -> None:
    """将排除字条目写入文件（汉字,删除时间），按删除时间从新到旧降序"""
    os.makedirs(os.path.dirname(EXCLUDE_FILE), exist_ok=True)
    try:
        sorted_items = sorted(
            entries.items(),
            key=lambda kv: (kv[1] != "", kv[1]),
            reverse=True,
        )
        with open(EXCLUDE_FILE, "w", encoding="utf-8") as f:
            f.write("汉字,删除时间\n")
            for char, deleted_at in sorted_items:
                f.write(f"{char},{deleted_at}\n")
    except Exception as e:
        print(f"保存排除字数据出错: {e}")


def save_excluded_chars(chars: set) -> None:
    """将排除字集合写入文件，已存在的保留原删除时间"""
    existing = load_excluded_entries()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    entries = {char: existing.get(char) or now for char in chars}
    save_excluded_entries(entries)


def add_excluded_char(char: str) -> bool:
    """添加一个排除字并记录删除时间，返回是否为新添加"""
    if not char:
        return False
    entries = load_excluded_entries()
    if char in entries:
        return False
    entries[char] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    save_excluded_entries(entries)
    return True


def remove_excluded_char(char: str) -> bool:
    """移除一个排除字，返回是否移除成功"""
    entries = load_excluded_entries()
    if char not in entries:
        return False
    del entries[char]
    save_excluded_entries(entries)
    return True


def classify_initial(initial: str) -> str:
    """根据声母确定其所属组别"""
    if not initial:
        return "零声母"

    # 一组：b p m f （唇音）
    if initial in ["b", "p", "m", "f"]:
        return "唇音"
    # 二组：d t n l （舌尖音）
    elif initial in ["d", "t", "n", "l"]:
        return "舌尖音"
    # 三组：g k h （舌根音）
    elif initial in ["g", "k", "h"]:
        return "舌根音"
    # 四组：j q x zh ch sh r z c s （舌面音、舌尖后音、舌尖前音）
    elif initial in ["j", "q", "x"]:
        return "舌面音"
    elif initial in ["zh", "ch", "sh", "r"]:
        return "舌尖后音"
    elif initial in ["z", "c", "s"]:
        return "舌尖前音"
    else:
        return "其他"


def build_initial_group_map(base_data: list) -> dict:
    """基于数据中实际出现的声母，构建 声母类型 -> [具体声母] 的映射（带缓存）"""
    global _initial_group_map_cache

    if _initial_group_map_cache is not None:
        return _initial_group_map_cache

    group_map = {}
    for item in base_data:
        pinyin_list = item.get("pinyin", [])
        if not pinyin_list:
            continue
        parsed = parse_pinyin(pinyin_list[0])
        initial = parsed["initial"]
        group = classify_initial(initial)
        group_map.setdefault(group, set()).add(initial)

    def sort_key(initial: str):
        # 零声母（空串）排最前，其余按长度、字母序
        return (0 if initial == "" else 1, len(initial), initial)

    _initial_group_map_cache = {
        group: sorted(initials, key=sort_key) for group, initials in group_map.items()
    }
    return _initial_group_map_cache


def build_final_group_map(base_data: list) -> dict:
    """基于数据中实际出现的韵母，构建 韵母类型 -> [具体音节] 的映射（带缓存）"""
    global _final_group_map_cache

    if _final_group_map_cache is not None:
        return _final_group_map_cache

    group_map = {}
    for item in base_data:
        pinyin_list = item.get("pinyin", [])
        if not pinyin_list:
            continue
        parsed = parse_pinyin(pinyin_list[0])
        final = parsed["final"]
        if not final:
            continue
        group = classify_final(final)
        group_map.setdefault(group, set()).add(final)

    # 组内按长度、字母顺序排序，便于前端展示
    _final_group_map_cache = {
        group: sorted(finals, key=lambda f: (len(f), f))
        for group, finals in group_map.items()
    }
    return _final_group_map_cache


def classify_final(final: str) -> str:
    """根据韵母确定其所属组别（按呼分类）"""
    if not final:
        return "未知"

    # 一类：a ai ao an ang (开口呼)
    if final in ["a", "ai", "ao", "an", "ang"]:
        return "开口呼"
    # 二类：e er ei en eng (开口呼)
    elif final in ["e", "er", "ei", "en", "eng"]:
        return "开口呼"
    # 三类：o ou ong (开口呼)
    elif final in ["o", "ou", "ong"]:
        return "开口呼"
    # 四类：i ia ie iao iou ian in iang ing iong v ve van vn (齐齿呼和撮口呼)
    elif final.startswith("i") or final in [
        "v",
        "ve",
        "van",
        "vn",
        "ü",
        "üe",
        "üan",
        "ün",
    ]:
        if final in ["iong"]:
            return "撮口呼"
        elif final.startswith("i"):
            return "齐齿呼"
        else:  # ü系列
            return "撮口呼"
    # 五类：u ua uo uai uei uan uen uang ueng (合口呼)
    elif final.startswith("u"):
        return "合口呼"
    else:
        return "其他"


def parse_pinyin(pinyin_str: str) -> dict:
    """解析拼音,提取声母、韵母和声调"""
    if not pinyin_str:
        return {"initial": "", "final": "", "tone": 0}

    # 声调标记
    tone_marks = {
        "ā": ("a", 1),
        "á": ("a", 2),
        "ǎ": ("a", 3),
        "à": ("a", 4),
        "ē": ("e", 1),
        "é": ("e", 2),
        "ě": ("e", 3),
        "è": ("e", 4),
        "ī": ("i", 1),
        "í": ("i", 2),
        "ǐ": ("i", 3),
        "ì": ("i", 4),
        "ō": ("o", 1),
        "ó": ("o", 2),
        "ǒ": ("o", 3),
        "ò": ("o", 4),
        "ū": ("u", 1),
        "ú": ("u", 2),
        "ǔ": ("u", 3),
        "ù": ("u", 4),
        "ǖ": ("ü", 1),
        "ǘ": ("ü", 2),
        "ǚ": ("ü", 3),
        "ǜ": ("ü", 4),
    }

    # 提取声调
    tone = 0
    clean_pinyin = pinyin_str
    for marked, (base, t) in tone_marks.items():
        if marked in pinyin_str:
            clean_pinyin = pinyin_str.replace(marked, base)
            tone = t
            break

    # 将特殊字符转换为标准字符
    # ɡ (U+0261) -> g (U+0067)
    clean_pinyin = clean_pinyin.replace("ɡ", "g")

    # 提取声母和韵母
    initials = [
        "b",
        "p",
        "m",
        "f",
        "d",
        "t",
        "n",
        "l",
        "g",
        "k",
        "h",
        "j",
        "q",
        "x",
        "zh",
        "ch",
        "sh",
        "r",
        "z",
        "c",
        "s",
        "y",
        "w",
    ]

    initial = ""
    final = clean_pinyin

    for init in sorted(initials, key=len, reverse=True):
        if clean_pinyin.startswith(init):
            initial = init
            final = clean_pinyin[len(init) :]
            break

    return {"initial": initial, "final": final, "tone": tone}


@app.get("/")
async def root():
    """返回主页"""
    return FileResponse("static/index.html")


@app.get("/api/chars", response_model=List[CharInfo])
async def get_chars(
    initial: Optional[str] = Query(None, description="声母"),
    final: Optional[str] = Query(None, description="韵母"),
    finals: Optional[str] = Query(
        None, description="韵母音节(逗号分隔,多选,如:a,ang,iao)"
    ),
    initials: Optional[str] = Query(
        None, description="声母(逗号分隔,多选,如:b,p,zh;零声母用空串)"
    ),
    initial_groups: Optional[str] = Query(
        None, description="声母组别(逗号分隔,如:唇音,舌尖音)"
    ),
    final_groups: Optional[str] = Query(
        None, description="韵母类别(逗号分隔,如:开口呼,齐齿呼)"
    ),
    tone: Optional[int] = Query(
        None, description="声调: 1-阴平, 2-阳平, 3-上声, 4-去声, 0-轻声"
    ),
    tones: Optional[str] = Query(
        None, description="声调(逗号分隔,多选,如:1,3;命中任意一个即可)"
    ),
    strokes_min: Optional[int] = Query(None, description="最小笔画数"),
    strokes_max: Optional[int] = Query(None, description="最大笔画数"),
    polyphone: Optional[str] = Query(
        None, description="多音字筛选: 1-多音字, 0-非多音字(音调数量超过1个即为多音字)"
    ),
    wuxing: Optional[str] = Query(None, description="五行属性: 金/木/水/火/土"),
    wuxings: Optional[str] = Query(
        None, description="五行属性(逗号分隔,多选,如:金,木;命中任意一个即可)"
    ),
    limit: int = Query(100, ge=1, le=2000, description="返回数量限制"),
    show_excluded: int = Query(
        0, ge=0, le=1, description="1-显示排除字(不过滤), 0-隐藏排除字(默认)"
    ),
):
    """根据条件筛选汉字"""
    base_data, detail_data = load_json_data()
    wuxing_map = load_wuxing_data()

    # 创建详细信息索引
    detail_index = {item["char"]: item for item in detail_data}

    # 解析声母组别和韵母类别
    selected_initial_groups = (
        [g.strip() for g in initial_groups.split(",") if g.strip()]
        if initial_groups
        else []
    )
    # 注意: initials 为空字符串时表示"零声母"，需保留而非忽略
    selected_initials = (
        [i.strip() for i in initials.split(",")] if initials is not None else []
    )
    selected_final_groups = (
        [g.strip() for g in final_groups.split(",") if g.strip()]
        if final_groups
        else []
    )
    selected_finals = (
        [f.strip() for f in finals.split(",") if f.strip()] if finals else []
    )
    selected_tones = []
    if tones:
        for t in tones.split(","):
            t = t.strip()
            if not t:
                continue
            try:
                selected_tones.append(int(t))
            except ValueError:
                continue
    selected_wuxings = (
        [w.strip() for w in wuxings.split(",") if w.strip()] if wuxings else []
    )

    results = []
    count = 0

    # 加载排除字集合
    excluded_set = load_excluded_chars()

    for item in base_data:
        if count >= limit:
            break

        char = item.get("char", "")
        pinyin_list = item.get("pinyin", [])
        strokes = item.get("strokes", 0)

        # 排除字过滤 (show_excluded=1 表示"显示排除字"，即不过滤)
        is_excluded = char in excluded_set
        if is_excluded and show_excluded == 0:
            continue

        # 笔画数筛选
        if strokes_min is not None and strokes < strokes_min:
            continue
        if strokes_max is not None and strokes > strokes_max:
            continue

        # 获取第一个拼音进行分析
        first_pinyin = pinyin_list[0] if pinyin_list else ""
        parsed = parse_pinyin(first_pinyin)

        # 声母筛选(精确匹配)
        if initial and parsed["initial"] != initial:
            continue

        # 具体声母筛选(多选,命中任意一个即可)
        if selected_initials and parsed["initial"] not in selected_initials:
            continue

        # 声母组别筛选(多选)
        if selected_initial_groups:
            char_initial_group = classify_initial(parsed["initial"])
            if char_initial_group not in selected_initial_groups:
                continue

        # 韵母筛选(精确匹配)
        if final and parsed["final"] != final:
            continue

        # 具体韵母音节筛选(多选,命中任意一个即可)
        if selected_finals and parsed["final"] not in selected_finals:
            continue

        # 韵母类别筛选(多选)
        if selected_final_groups:
            char_final_group = classify_final(parsed["final"])
            if char_final_group not in selected_final_groups:
                continue

        # 声调筛选
        if tone is not None and parsed["tone"] != tone:
            continue

        # 声调多选(命中任意一个即可)
        if selected_tones and parsed["tone"] not in selected_tones:
            continue

        # 五行筛选
        char_wuxing = wuxing_map.get(char, "")
        if wuxing and char_wuxing != wuxing:
            continue
        if selected_wuxings and char_wuxing not in selected_wuxings:
            continue

        # 多音字筛选(根据音调数量判断,超过1个音调即为多音字)
        if polyphone is not None:
            # 统计该字所有读音中不同的声调数量
            tone_set = set()
            for p in pinyin_list:
                tone_set.add(parse_pinyin(p)["tone"])
            is_polyphone = len(tone_set) > 1
            if (polyphone == "1" and not is_polyphone) or (
                polyphone == "0" and is_polyphone
            ):
                continue

        # 获取释义
        explanations = []
        if char in detail_index:
            pronunciations = detail_index[char].get("pronunciations", [])
            if pronunciations:
                for exp in pronunciations[0].get("explanations", []):
                    if "content" in exp:
                        explanations.append(exp["content"])

        char_info = CharInfo(
            char=char,
            pinyin=pinyin_list,
            strokes=strokes,
            radicals=item.get("radicals", ""),
            tone=parsed["tone"],
            initial=parsed["initial"],
            final=parsed["final"],
            initial_group=classify_initial(parsed["initial"]),
            final_group=classify_final(parsed["final"]),
            frequency=item.get("frequency", 0),
            structure=item.get("structure", ""),
            explanations=explanations[:3],  # 只取前3个释义
            wuxing=char_wuxing,
            excluded=is_excluded,
        )

        results.append(char_info)
        count += 1

    return results


@app.get("/api/filters")
async def get_filters():
    """获取可用的筛选选项"""
    base_data, _ = load_json_data()

    initials = set()
    finals = set()
    tones = set()
    stroke_counts = set()

    for item in base_data:
        pinyin_list = item.get("pinyin", [])
        if pinyin_list:
            parsed = parse_pinyin(pinyin_list[0])
            if parsed["initial"]:
                initials.add(parsed["initial"])
            if parsed["final"]:
                finals.add(parsed["final"])
            tones.add(parsed["tone"])
        stroke_counts.add(item.get("strokes", 0))

    # 每个韵母类型下的具体音节列表
    final_group_map = build_final_group_map(base_data)
    # 每个声母类型下的具体声母列表
    initial_group_map = build_initial_group_map(base_data)

    # 五行属性选项（按金木水火土顺序，仅返回数据中实际存在的）
    wuxing_values = set(load_wuxing_data().values())
    wuxing_order = ["金", "木", "水", "火", "土"]
    wuxings = [w for w in wuxing_order if w in wuxing_values]
    wuxings += sorted(w for w in wuxing_values if w and w not in wuxing_order)

    return {
        "initials": sorted(list(initials)),
        "finals": sorted(list(finals)),
        "finals_by_group": final_group_map,
        "initials_by_group": initial_group_map,
        "tones": sorted(list(tones)),
        "wuxings": wuxings,
        "stroke_range": [min(stroke_counts), max(stroke_counts)],
    }


def load_poetry_data():
    """加载诗词数据（带缓存）"""
    global _poetry_cache

    # 如果已缓存，直接返回
    if _poetry_cache is not None:
        return _poetry_cache

    base_dir = os.path.dirname(__file__)
    data_dir = os.path.join(base_dir, "data")

    poetry_files = [
        "唐诗.json",
        "宋词.json",
        "古诗三百首.json",
        "诗经.json",
        "楚辞.json",
        "乐府诗集.json",
        "辞赋.json",
    ]

    all_poetry = []

    for filename in poetry_files:
        filepath = os.path.join(data_dir, filename)
        if not os.path.exists(filepath):
            continue

        try:
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()
                # 解析JSON数组
                import re

                depth = 0
                start = 0
                poems_in_file = []

                for i, char in enumerate(content):
                    if char == "{":
                        if depth == 0:
                            start = i
                        depth += 1
                    elif char == "}":
                        depth -= 1
                        if depth == 0:
                            obj_str = content[start : i + 1]
                            try:
                                poem = json.loads(obj_str)
                                poem["_source_file"] = filename
                                poems_in_file.append(poem)
                            except json.JSONDecodeError:
                                continue

                all_poetry.extend(poems_in_file)
                print(f"加载 {filename}: {len(poems_in_file)} 首")
        except Exception as e:
            print(f"加载 {filename} 出错: {e}")

    _poetry_cache = all_poetry
    print(f"总共加载 {len(all_poetry)} 首诗词")
    return all_poetry


def split_poetry_content(content: str, source_file: str) -> list:
    """根据诗词类型分割内容成句子"""
    import re

    if not content:
        return []

    # 辞赋按标点符号分隔（逗号、句号、问号、感叹号、分号等）
    if source_file == "辞赋.json":
        # 使用正则表达式分割，保留分隔符
        sentences = re.split(r"([。？！；.!?;])", content)
        # 重新组合句子和标点
        result = []
        for i in range(0, len(sentences), 2):
            sentence = sentences[i].strip()
            if i + 1 < len(sentences):
                punctuation = sentences[i + 1]
                if sentence:
                    result.append(sentence + punctuation)
            elif sentence:
                result.append(sentence)
        return [s for s in result if s.strip()]
    else:
        # 诗词按【。？！】分隔
        sentences = re.split(r"([。？！])", content)
        # 重新组合句子和标点
        result = []
        for i in range(0, len(sentences), 2):
            sentence = sentences[i].strip()
            if i + 1 < len(sentences):
                punctuation = sentences[i + 1]
                if sentence:
                    result.append(sentence + punctuation)
            elif sentence:
                result.append(sentence)
        return [s for s in result if s.strip()]


def find_char_references(char: str, limit: int = 3) -> list:
    """查找汉字在诗词中的引用，返回三句一组的完整组"""
    poetry_data = load_poetry_data()
    references = []

    for poem in poetry_data:
        content = poem.get("content", "")
        if not content or char not in content:
            continue

        # 分割成句子
        sentences = split_poetry_content(content, poem.get("_source_file", ""))

        # 找到包含该字的句子索引
        matching_indices = []
        for idx, sentence in enumerate(sentences):
            if char in sentence:
                matching_indices.append(idx)

        # 为每个匹配的句子，找出它所在的三句组
        added_groups = set()
        for idx in matching_indices:
            # 计算三句组的起始索引（每3句为一组）
            group_start = (idx // 3) * 3
            group_end = min(group_start + 3, len(sentences))

            # 创建组的唯一标识
            group_key = f"{poem.get('title', '')}_{group_start}"
            if group_key in added_groups:
                continue

            # 提取完整的三句组
            group_sentences = sentences[group_start:group_end]

            # 确保是完整的三句组（如果不是最后一组且不足3句，则跳过）
            if group_end - group_start < 3 and group_end < len(sentences):
                continue

            reference = {
                "title": poem.get("title", ""),
                "author": poem.get("author", ""),
                "dynasty": poem.get("dynasty", ""),
                "book": poem.get("book", ""),
                "sentences": group_sentences,
                "full_text": "".join(group_sentences),
            }

            references.append(reference)
            added_groups.add(group_key)

            # 达到限制数量
            if len(references) >= limit:
                return references

    return references


@app.get("/api/char-references")
async def get_char_references(
    char: str = Query(..., description="要查找引用的汉字"),
    limit: int = Query(3, ge=1, le=10, description="返回的引用组数"),
):
    """获取汉字在诗词中的引用（三句一组）"""
    try:
        references = find_char_references(char, limit)
        return {"char": char, "references": references, "total": len(references)}
    except Exception as e:
        return {"char": char, "references": [], "total": 0, "error": str(e)}


@app.get("/api/exclude")
async def get_exclude_list():
    """获取当前排除字列表"""
    chars = sorted(load_excluded_chars())
    return {"chars": chars, "count": len(chars)}


@app.post("/api/exclude/{char}")
async def add_exclude(char: str):
    """添加一个排除字"""
    added = add_excluded_char(char)
    chars = sorted(load_excluded_chars())
    return {"char": char, "added": added, "chars": chars, "count": len(chars)}


@app.delete("/api/exclude/{char}")
async def remove_exclude(char: str):
    """移除一个排除字"""
    removed = remove_excluded_char(char)
    chars = sorted(load_excluded_chars())
    return {"char": char, "removed": removed, "chars": chars, "count": len(chars)}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
