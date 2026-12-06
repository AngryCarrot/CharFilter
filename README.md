# 汉字筛选服务

一个基于FastAPI的汉字筛选服务,可以按照声母、韵母、声调、笔画等条件筛选常用汉字,并展示汉字的详细信息。

## 功能特点

- 🔍 **多条件筛选**:支持按声母、韵母、声调、笔画数范围筛选
- 📊 **详细信息**:展示拼音、笔画、部首、结构、释义等信息
- 🎯 **智能分类**:自动识别声母组别(唇音、舌尖音、舌根音等)和韵母类别(开口呼、齐齿呼、合口呼、撮口呼)
- 🎨 **美观界面**:响应式设计,支持桌面和移动端
- ⚡ **快速搜索**:高效的JSON数据解析和筛选算法

## 安装依赖

项目使用 `uv` 管理依赖:

```bash
# 如果还没有安装uv,先安装
pip install uv

# 同步依赖
uv sync
```

## 启动服务

### 方法1: 使用启动脚本 (Windows)

```bash
start.bat
```

### 方法2: 使用uv命令

```bash
uv run server.py
```

### 方法3: 直接运行

```bash
# 激活虚拟环境后
python server.py
```

## 访问服务

服务启动后,在浏览器中访问:

- **主页**: http://localhost:8000
- **API文档**: http://localhost:8000/docs
- **备用文档**: http://localhost:8000/redoc

## API接口

### 1. 获取筛选选项

**GET** `/api/filters`

返回可用的声母、韵母、声调和笔画范围。

**响应示例:**
```json
{
  "initials": ["b", "p", "m", "f", ...],
  "finals": ["a", "o", "e", "i", ...],
  "tones": [0, 1, 2, 3, 4],
  "wuxings": ["金", "木", "水", "火", "土"],
  "stroke_range": [1, 30]
}
```

### 2. 筛选汉字

**GET** `/api/chars`

**查询参数:**
- `initial` (可选): 声母,如 "zh", "sh", "b", "p" 等
- `final` (可选): 韵母,如 "ang", "ing", "ao" 等
- `tone` (可选): 声调 (1-阴平, 2-阳平, 3-上声, 4-去声, 0-轻声)
- `tones` (可选): 声调多选(逗号分隔,命中任意一个即可),如 "1,3"
- `strokes_min` (可选): 最小笔画数
- `strokes_max` (可选): 最大笔画数
- `wuxing` (可选): 五行属性,如 "金"、"木"、"水"、"火"、"土"
- `wuxings` (可选): 五行属性多选(逗号分隔,命中任意一个即可),如 "金,木"
- `limit` (可选): 返回数量限制 (默认100, 最大1000)

**响应示例:**
```json
[
  {
    "char": "中",
    "pinyin": ["zhōng", "zhòng"],
    "strokes": 4,
    "radicals": "丨",
    "tone": 1,
    "initial": "zh",
    "final": "ong",
    "initial_group": "舌尖后音",
    "final_group": "开口呼",
    "frequency": 0,
    "structure": "D0",
    "explanations": ["(指事。甲骨文字形...", "..."]
  }
]
```

**返回字段说明:**
- `initial_group`: 声母组别,包括: 零声母、唇音、舌尖音、舌根音、舌面音、舌尖后音、舌尖前音
- `final_group`: 韵母类别,包括: 开口呼、齐齿呼、合口呼、撮口呼

## 使用示例

### 命令行使用 (curl)

```bash
# 查询所有声母为"zh"的汉字
curl "http://localhost:8000/api/chars?initial=zh&limit=10"

# 查询第一声或第三声的汉字
curl "http://localhost:8000/api/chars?tones=1,3&limit=10"

# 查询笔画数在5-10之间的汉字
curl "http://localhost:8000/api/chars?strokes_min=5&strokes_max=10&limit=10"

# 组合查询:声母为"sh",韵母为"i",第三声
curl "http://localhost:8000/api/chars?initial=sh&final=i&tone=3"

# 查询五行为"金"或"木"的汉字
curl "http://localhost:8000/api/chars?wuxings=金,木&limit=10"
```

### Python使用

```python
import requests

# 查询声母为"b"的汉字
response = requests.get(
    "http://localhost:8000/api/chars",
    params={"initial": "b", "limit": 20}
)
chars = response.json()

for char in chars:
    print(f"{char['char']}: {char['pinyin'][0]} ({char['strokes']}画)")
```

## 数据来源

汉字数据来自 [chinese-dictionary](data/chinese-dictionary/) 项目:
- `char_common_base.json`: 汉字基础信息(笔画、拼音、部首等)
- `char_common_detail.json`: 汉字详细信息(释义、例句等)

其余数据文件:
- `五行信息.csv`: 汉字五行、部首、笔画、繁体、五笔等对照信息
- `exclude.txt`: 排除字列表,两列格式 `汉字,删除时间`,按删除时间从新到旧降序
- `诗经.json`、`楚辞.json`、`唐诗.json`、`宋词.json`、`辞赋.json`、`古诗三百首.json`、`乐府诗集.json`: 诗词语料,每项包含 `content`、`title`、`author`、`book`、`dynasty` 字段

## 技术栈

- **后端**: FastAPI + Uvicorn
- **前端**: HTML5 + CSS3 + Vanilla JavaScript
- **数据处理**: Python JSON解析

## 项目结构

```
CharFilter/
├── server.py              # FastAPI主服务
├── static/
│   └── index.html        # 前端页面
├── data/
│   ├── chinese-dictionary/   # 汉字字典原始数据
│   │   └── character/
│   │       └── common/
│   │           ├── char_common_base.json
│   │           └── char_common_detail.json
│   ├── 五行信息.csv         # 汉字五行信息(编号、汉字、拼音、部首、笔画、五行、繁体、五笔)
│   ├── exclude.txt         # 排除字列表(汉字,删除时间),按删除时间降序
│   ├── 诗经.json           # 诗词语料
│   ├── 楚辞.json           # 诗词语料
│   ├── 唐诗.json           # 诗词语料
│   ├── 宋词.json           # 诗词语料
│   ├── 辞赋.json           # 诗词语料
│   ├── 古诗三百首.json     # 诗词语料
│   └── 乐府诗集.json       # 诗词语料
├── start.bat             # Windows启动脚本
└── pyproject.toml        # 项目配置
```

## 注意事项

1. 首次加载可能需要一些时间来解析JSON数据
2. 建议每次查询设置合理的limit值,避免返回过多数据
3. 数据文件较大,请确保有足够的内存
4. `data/exclude.txt` 为两列格式 `汉字,删除时间`,新增排除字时会自动记录删除时间

## License

本项目使用的汉字字典数据遵循原项目的开源协议。
