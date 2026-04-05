import re
from .legacy_node_io import io as comfy_io
from .nodes_shared import JimengClientType
from .models_config import SEEDREAM_4_MODEL_MAP
from .constants import (
    MAX_SEED,
    MIN_SEED,
    MAX_GENERATION_COUNT,
)

RECOMMENDED_SIZES_V3 = [
    "1024x1024 (1:1)",
    "864x1152 (3:4)",
    "1152x864 (4:3)",
    "1280x720 (16:9)",
    "720x1280 (9:16)",
    "832x1248 (2:3)",
    "1248x832 (3:2)",
    "1512x648 (21:9)",
    "Custom",
]

RECOMMENDED_SIZES_V4 = [
    "2K (adaptive)",
    "4K (adaptive)",
    "2048x2048 (1:1)",
    "2304x1728 (4:3)",
    "1728x2304 (3:4)",
    "2848x1600 (16:9)",
    "1600x2848 (9:16)",
    "2496x1664 (3:2)",
    "1664x2496 (2:3)",
    "3136x1344 (21:9)",
    "4096x4096 (1:1)",
    "4704x3520 (4:3)",
    "3520x4704 (3:4)",
    "5504x3040 (16:9)",
    "3040x5504 (9:16)",
    "4992x3328 (3:2)",
    "3328x4992 (2:3)",
    "6240x2656 (21:9)",
    "Custom",
]

RECOMMENDED_SIZES_V5 = [
    "2K (adaptive)",
    "3K (adaptive)",
    "2048x2048 (1:1)",
    "2304x1728 (4:3)",
    "1728x2304 (3:4)",
    "2848x1600 (16:9)",
    "1600x2848 (9:16)",
    "2496x1664 (3:2)",
    "1664x2496 (2:3)",
    "3136x1344 (21:9)",
    "3072x3072 (1:1)",
    "3456x2592 (4:3)",
    "2592x3456 (3:4)",
    "4096x2304 (16:9)",
    "2304x4096 (9:16)",
    "2496x3744 (2:3)",
    "3744x2496 (3:2)",
    "4704x2016 (21:9)",
    "Custom",
]


def _parse_ratio(ratio_str: str):
    """
    将比例字符串解析为 (w, h) 元组。
    支持格式：'16:9'、'16/9'、'16x9'、'16-9'，以及括号内格式 '(16:9)'。
    返回 None 表示解析失败。
    """
    ratio_str = ratio_str.strip().strip("()")
    m = re.match(r"^(\d+(?:\.\d+)?)\s*[:x/\-]\s*(\d+(?:\.\d+)?)$", ratio_str)
    if m:
        return float(m.group(1)), float(m.group(2))
    return None


def resolve_size(size_input: str, recommended_sizes: list) -> str:
    """
    将外部传入的 size 字符串解析并匹配到 recommended_sizes 列表中的最佳条目。

    匹配策略（优先级从高到低）：
    1. 精确匹配列表中的某个选项（大小写不敏感）。
    2. 解析为宽高比后，与列表中每项括号内的比例做精确匹配。
    3. 若列表中存在多个同比例选项，选择分辨率最高的一个。
    4. 若无法匹配，返回原始输入（留给后续 Custom 逻辑处理）。

    示例：
        '1:1'    -> '2048x2048 (1:1)'  (V4/V5 列表)
        '16:9'   -> '2848x1600 (16:9)' (V4/V5 列表)
        '9:16'   -> '1600x2848 (9:16)'
        'Custom' -> 'Custom'
    """
    stripped = size_input.strip()

    # 1. 精确匹配
    for option in recommended_sizes:
        if option.strip().lower() == stripped.lower():
            return option

    # 2. 尝试解析为比例，然后在列表中查找
    parsed = _parse_ratio(stripped)
    if parsed is None:
        # 也尝试从括号内容中解析，例如用户输入 "(16:9)"
        parsed = _parse_ratio(stripped)

    if parsed is not None:
        w_ratio, h_ratio = parsed
        # 化简比例：统一归一化为 w/h 浮点数进行比较
        input_ratio = w_ratio / h_ratio

        best_option = None
        best_pixels = -1

        for option in recommended_sizes:
            if option in ("Custom",):
                continue
            # 提取括号内的比例，例如 "2848x1600 (16:9)" -> "16:9"
            bracket_match = re.search(r"\((.+?)\)", option)
            if bracket_match:
                opt_ratio_str = bracket_match.group(1)
                opt_parsed = _parse_ratio(opt_ratio_str)
                if opt_parsed is None:
                    continue
                opt_ratio = opt_parsed[0] / opt_parsed[1]
                # 允许浮点误差 0.01
                if abs(opt_ratio - input_ratio) < 0.01:
                    # 计算该选项的像素数，选分辨率最高的
                    dim_match = re.match(r"(\d+)x(\d+)", option.strip())
                    if dim_match:
                        pixels = int(dim_match.group(1)) * int(dim_match.group(2))
                        if pixels > best_pixels:
                            best_pixels = pixels
                            best_option = option

        if best_option is not None:
            return best_option

    # 3. 无法匹配，原样返回，让后续逻辑当作 Custom 处理
    return stripped


def get_image_generation_inputs(
    recommended_sizes,
    default_width=1024,
    default_height=1024,
    enable_group_generation=False,
    enable_web_search=False,
):
    """
    获取图片生成相关的输入定义。
    包含预设尺寸选择、自定义宽度和高度、种子、生成数量和水印开关。
    """
    inputs = [
        comfy_io.String.Input("size", default=recommended_sizes[0]),
        comfy_io.Int.Input("width", default=default_width, min=1, max=8192),
        comfy_io.Int.Input("height", default=default_height, min=1, max=8192),
        comfy_io.Int.Input("seed", default=0, min=MIN_SEED, max=MAX_SEED),
    ]

    if enable_group_generation:
        inputs.extend(
            [
                comfy_io.Boolean.Input(
                    "enable_group_generation",
                    default=False,
                    tooltip="On=Group, Off=Single",
                ),
                comfy_io.Int.Input("max_images", default=1, min=1, max=15),
            ]
        )

    if enable_web_search:
        inputs.append(
            comfy_io.Boolean.Input(
                "enable_web_search",
                default=False,
                tooltip="Enable internet search capabilities",
            )
        )

    inputs.extend(
        [
            comfy_io.Int.Input(
                "generation_count", default=1, min=1, max=MAX_GENERATION_COUNT
            ),
            comfy_io.Boolean.Input("watermark", default=False),
        ]
    )

    return inputs
