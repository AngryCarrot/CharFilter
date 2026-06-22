from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import json
import os
from typing import Optional, List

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


# 全局缓存
_base_data_cache = None
_detail_data_cache = None


def load_json_data():
    """加载JSON数据（带缓存）"""
    global _base_data_cache, _detail_data_cache
    
    # 如果已缓存，直接返回
    if _base_data_cache is not None and _detail_data_cache is not None:
        return _base_data_cache, _detail_data_cache
    
    base_dir = os.path.dirname(__file__)
    data_dir = os.path.join(base_dir, "data", "chinese-dictionary", "character", "common")
    
    print(f"开始加载数据文件...")
    print(f"数据目录: {data_dir}")
    
    # 加载基础信息 (JSON Lines格式 - 每行一个JSON对象)
    base_data = []
    base_file = os.path.join(data_dir, "char_common_base.json")
    print(f"加载基础数据: {base_file}")
    
    with open(base_file, 'r', encoding='utf-8') as f:
        content = f.read()
        # 尝试作为JSON数组解析
        try:
            # 如果是标准JSON数组格式
            import re
            # 查找所有的JSON对象
            objects = re.findall(r'\{[^{}]*\}', content)
            for obj_str in objects:
                try:
                    base_data.append(json.loads(obj_str))
                except json.JSONDecodeError:
                    continue
        except Exception as e:
            print(f"解析基础数据出错: {e}")
            # 回退到逐行解析
            for line in content.split('\n'):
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
    
    with open(detail_file, 'r', encoding='utf-8') as f:
        content = f.read()
        # 尝试作为JSON数组解析
        try:
            import re
            # 查找所有的JSON对象（处理嵌套的大括号）
            # 使用更智能的解析方法
            depth = 0
            start = 0
            for i, char in enumerate(content):
                if char == '{':
                    if depth == 0:
                        start = i
                    depth += 1
                elif char == '}':
                    depth -= 1
                    if depth == 0:
                        obj_str = content[start:i+1]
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


def classify_initial(initial: str) -> str:
    """根据声母确定其所属组别"""
    if not initial:
        return "零声母"
    
    # 一组：b p m f （唇音）
    if initial in ['b', 'p', 'm', 'f']:
        return "唇音"
    # 二组：d t n l （舌尖音）
    elif initial in ['d', 't', 'n', 'l']:
        return "舌尖音"
    # 三组：g k h （舌根音）
    elif initial in ['g', 'k', 'h']:
        return "舌根音"
    # 四组：j q x zh ch sh r z c s （舌面音、舌尖后音、舌尖前音）
    elif initial in ['j', 'q', 'x']:
        return "舌面音"
    elif initial in ['zh', 'ch', 'sh', 'r']:
        return "舌尖后音"
    elif initial in ['z', 'c', 's']:
        return "舌尖前音"
    else:
        return "其他"


def classify_final(final: str) -> str:
    """根据韵母确定其所属组别（按呼分类）"""
    if not final:
        return "未知"
    
    # 一类：a ai ao an ang (开口呼)
    if final in ['a', 'ai', 'ao', 'an', 'ang']:
        return "开口呼"
    # 二类：e er ei en eng (开口呼)
    elif final in ['e', 'er', 'ei', 'en', 'eng']:
        return "开口呼"
    # 三类：o ou ong (开口呼)
    elif final in ['o', 'ou', 'ong']:
        return "开口呼"
    # 四类：i ia ie iao iou ian in iang ing iong v ve van vn (齐齿呼和撮口呼)
    elif final.startswith('i') or final in ['v', 've', 'van', 'vn', 'ü', 'üe', 'üan', 'ün']:
        if final in ['iong']:
            return "撮口呼"
        elif final.startswith('i'):
            return "齐齿呼"
        else:  # ü系列
            return "撮口呼"
    # 五类：u ua uo uai uei uan uen uang ueng (合口呼)
    elif final.startswith('u'):
        return "合口呼"
    else:
        return "其他"


def parse_pinyin(pinyin_str: str) -> dict:
    """解析拼音,提取声母、韵母和声调"""
    if not pinyin_str:
        return {"initial": "", "final": "", "tone": 0}
    
    # 声调标记
    tone_marks = {
        'ā': ('a', 1), 'á': ('a', 2), 'ǎ': ('a', 3), 'à': ('a', 4),
        'ē': ('e', 1), 'é': ('e', 2), 'ě': ('e', 3), 'è': ('e', 4),
        'ī': ('i', 1), 'í': ('i', 2), 'ǐ': ('i', 3), 'ì': ('i', 4),
        'ō': ('o', 1), 'ó': ('o', 2), 'ǒ': ('o', 3), 'ò': ('o', 4),
        'ū': ('u', 1), 'ú': ('u', 2), 'ǔ': ('u', 3), 'ù': ('u', 4),
        'ǖ': ('ü', 1), 'ǘ': ('ü', 2), 'ǚ': ('ü', 3), 'ǜ': ('ü', 4),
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
    clean_pinyin = clean_pinyin.replace('ɡ', 'g')
    
    # 提取声母和韵母
    initials = ['b', 'p', 'm', 'f', 'd', 't', 'n', 'l', 'g', 'k', 'h', 
                'j', 'q', 'x', 'zh', 'ch', 'sh', 'r', 'z', 'c', 's', 'y', 'w']
    
    initial = ""
    final = clean_pinyin
    
    for init in sorted(initials, key=len, reverse=True):
        if clean_pinyin.startswith(init):
            initial = init
            final = clean_pinyin[len(init):]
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
    initial_groups: Optional[str] = Query(None, description="声母组别(逗号分隔,如:唇音,舌尖音)"),
    final_groups: Optional[str] = Query(None, description="韵母类别(逗号分隔,如:开口呼,齐齿呼)"),
    tone: Optional[int] = Query(None, description="声调: 1-阴平, 2-阳平, 3-上声, 4-去声, 0-轻声"),
    strokes_min: Optional[int] = Query(None, description="最小笔画数"),
    strokes_max: Optional[int] = Query(None, description="最大笔画数"),
    limit: int = Query(100, ge=1, le=1000, description="返回数量限制")
):
    """根据条件筛选汉字"""
    base_data, detail_data = load_json_data()
    
    # 创建详细信息索引
    detail_index = {item["char"]: item for item in detail_data}
    
    # 解析声母组别和韵母类别
    selected_initial_groups = [g.strip() for g in initial_groups.split(',') if g.strip()] if initial_groups else []
    selected_final_groups = [g.strip() for g in final_groups.split(',') if g.strip()] if final_groups else []
    
    results = []
    count = 0
    
    for item in base_data:
        if count >= limit:
            break
        
        char = item.get("char", "")
        pinyin_list = item.get("pinyin", [])
        strokes = item.get("strokes", 0)
        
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
        
        # 声母组别筛选(多选)
        if selected_initial_groups:
            char_initial_group = classify_initial(parsed["initial"])
            if char_initial_group not in selected_initial_groups:
                continue
        
        # 韵母筛选(精确匹配)
        if final and parsed["final"] != final:
            continue
        
        # 韵母类别筛选(多选)
        if selected_final_groups:
            char_final_group = classify_final(parsed["final"])
            if char_final_group not in selected_final_groups:
                continue
        
        # 声调筛选
        if tone is not None and parsed["tone"] != tone:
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
            explanations=explanations[:3]  # 只取前3个释义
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
    
    return {
        "initials": sorted(list(initials)),
        "finals": sorted(list(finals)),
        "tones": sorted(list(tones)),
        "stroke_range": [min(stroke_counts), max(stroke_counts)]
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
