import sys
import svgwrite
import textwrap


class TreeNode:
    def __init__(self, text):
        self.text = text
        self.text_lines = []
        self.children = []
        self.x = 0
        self.y = 0
        self.width = 0
        self.height = 0
        self.depth = 0
        self.wbs_label = None
        self.is_leaf = False


def parse_tree(file_path):
    import ast

    with open(file_path, 'r', encoding='utf-8-sig') as f:
        lines = f.readlines()

    config_block = []
    config = {}
    data_lines = []
    in_config = False
    in_data = False

    for line in lines:
        if line.strip() == '--- config':
            in_config = True
            continue
        elif line.strip() == '--- data':
            in_config = False
            in_data = True
            continue

        if in_config:
            config_block.append(line)
        elif in_data:
            data_lines.append(line)

        # Parse full config block using literal_eval
    import ast
    try:
        config_str = "".join(config_block)
        config = ast.literal_eval(config_str)
    except Exception as e:
        raise ValueError(f"Failed to parse config block: {e}")

    root = None
    stack = []

    # Normalize base indentation to allow root to be indented
    min_indent = None
    for line in data_lines:
        if line.strip():
            stripped = line.lstrip('	')
            indent = len(line) - len(stripped)
            if min_indent is None or indent < min_indent:
                min_indent = indent

    if min_indent is None:
        raise ValueError("No tree data found after '--- data'")

    for line in data_lines:
        if not line.strip():
            continue
        stripped = line.lstrip('	')
        indent = len(line) - len(stripped)
        depth = indent - min_indent
        if depth < 0:
            depth = 0
        depth = len(line) - len(stripped)
        node = TreeNode(stripped.strip().replace('﻿', ''))
        node.depth = depth

        if depth == 0:
            root = node
            stack = [(depth, node)]
        else:
            while stack and stack[-1][0] >= depth:
                stack.pop()
            parent = stack[-1][1]
            parent.children.append(node)
            stack.append((depth, node))

    if root is None:
        raise ValueError(
            "No root node found. Ensure the first line after '--- data' is not indented and represents the root.")

    return root, config


def assign_wbs_codes(node, path=None, level=0, wbsprefixes=None):
    if path is None:
        path = []

    for i, child in enumerate(node.children, start=1):
        new_path = path + [i]
        code_number = ".".join(map(str, new_path))
        label = code_number

        is_leaf = not child.children

        if wbsprefixes:
            candidates = []
            for entry in wbsprefixes:
                if len(entry) == 3:
                    spec, prefix, priority = entry
                else:
                    spec, prefix = entry
                    if spec == "leaf":
                        priority = 0
                    elif spec == "non-leaf":
                        priority = 1
                    elif spec.isdigit():
                        priority = 2
                    elif "-" in spec and all(part.strip().isdigit() for part in spec.split("-")):
                        priority = 3
                    else:
                        priority = 99

                if spec == "leaf" and is_leaf:
                    candidates.append((priority, prefix))
                elif spec == "non-leaf" and not is_leaf:
                    candidates.append((priority, prefix))
                elif spec.isdigit() and int(spec) == level + 1:
                    candidates.append((priority, prefix))
                elif "-" in spec and all(part.strip().isdigit() for part in spec.split("-")):
                    start, end = map(int, spec.split("-"))
                    if start <= level + 1 <= end:
                        candidates.append((priority, prefix))

            if candidates:
                candidates.sort()
                label = f"{candidates[0][1]}{code_number}"

        child.wbs_label = label
        assign_wbs_codes(child, new_path, level + 1, wbsprefixes)


def get_node_format(level, is_leaf, node_text_formats):
    if not node_text_formats:
        return {}

    prioritized = []
    for entry in node_text_formats:
        if len(entry) == 3:
            spec, fmt, priority = entry
        else:
            spec, fmt = entry
            # Default priority rules
            if spec == "leaf":
                priority = 0
            elif spec == "non-leaf":
                priority = 1
            elif spec.isdigit():
                priority = 2
            elif "-" in spec and all(part.strip().isdigit() for part in spec.split("-")):
                priority = 3
            else:
                priority = 99

        if spec == "leaf" and is_leaf:
            prioritized.append((priority, fmt))
        elif spec == "non-leaf" and not is_leaf:
            prioritized.append((priority, fmt))
        elif spec.isdigit() and int(spec) == level:
            prioritized.append((priority, fmt))
        elif "-" in spec and all(part.strip().isdigit() for part in spec.split("-")):
            start, end = map(int, spec.split("-"))
            if start <= level <= end:
                prioritized.append((priority, fmt))

    if prioritized:
        prioritized.sort()
        return prioritized[0][1] if isinstance(prioritized[0][1], dict) else {}
    return {}

    prioritized = []
    for spec, fmt in node_text_formats:
        if spec == "leaf" and is_leaf:
            prioritized.append((0, fmt))
        elif spec == "non-leaf" and not is_leaf:
            prioritized.append((1, fmt))
        elif spec.isdigit() and int(spec) == level:
            prioritized.append((2, fmt))
        elif "-" in spec and all(part.strip().isdigit() for part in spec.split("-")):
            start, end = map(int, spec.split("-"))
            if start <= level <= end:
                prioritized.append((3, fmt))

    if prioritized:
        prioritized.sort()
        return prioritized[0][1] if isinstance(prioritized[0][1], dict) else {}
    return {}


def assign_positions(node, sibling_spacing=6, text_margin_x=50, text_margin_y=50, font_size=12,
                     target_aspect_ratio=1 / 20, horizontal_compression_ratio=1.0, vertical_compression_ratio=1.0):
    adjusted_text_margin_y = text_margin_y * vertical_compression_ratio
    levels = {}
    sibling_spacing *= horizontal_compression_ratio

    def helper(n, depth):
        nonlocal current_x

        display_text = n.text
        if n.wbs_label:
            display_text = f"{n.text}"

        target_area = len(display_text) * 6 * font_size
        target_width = int((target_area / target_aspect_ratio) ** 0.5)
        max_chars_per_line = max(5, target_width // 6)
        wrapped_lines = textwrap.wrap(display_text, width=max_chars_per_line, break_long_words=False)

        n.is_leaf = not n.children
        if n.wbs_label:
            label = f"{n.wbs_label}:"
            wrapped_lines = [label + ' ' + wrapped_lines[0]] + wrapped_lines[1:] if wrapped_lines else [label]

        n.text_lines = wrapped_lines
        max_line_length = max(len(line) for line in wrapped_lines) if wrapped_lines else 0

        effective_margin_x = max(4, text_margin_x * horizontal_compression_ratio)
        n.width = max_line_length * 6 + 2 * effective_margin_x
        n.height = len(wrapped_lines) * font_size + 2 * adjusted_text_margin_y

        if depth not in levels:
            levels[depth] = []
        levels[depth].append(n)

        if n.is_leaf:
            n.x = current_x
            current_x += n.width + sibling_spacing
        else:
            for child in n.children:
                helper(child, depth + 1)
            n.x = sum(child.x + child.width / 2 for child in n.children) / len(n.children) - n.width / 2

    current_x = 0
    helper(node, 0)

    for depth, nodes in levels.items():
        max_height = max(n.height for n in nodes)
        line_spacing = font_size * 5 * vertical_compression_ratio
        base_y = depth * (line_spacing + max_height)
        for n in nodes:
            n.y = base_y


def get_tree_bounds(node, bounds):
    bounds['min_x'] = min(bounds['min_x'], node.x)
    bounds['max_x'] = max(bounds['max_x'], node.x + node.width)
    bounds['min_y'] = min(bounds['min_y'], node.y)
    bounds['max_y'] = max(bounds['max_y'], node.y + node.height)
    for child in node.children:
        get_tree_bounds(child, bounds)


def find_target_node_by_wbs(node, wbs):
    if node.wbs_label and node.wbs_label.strip() == wbs.strip():
        return node
    for child in node.children:
        result = find_target_node_by_wbs(child, wbs)
        if result:
            return result
    return None


def draw_tree(root, output_file, text_margin_y=49.5, font_size=12, node_text_formats=None):
    bounds = {'min_x': float('inf'), 'max_x': float('-inf'), 'min_y': float('inf'), 'max_y': float('-inf')}
    get_tree_bounds(root, bounds)

    margin = 50
    width = int(bounds['max_x'] - bounds['min_x'] + 2 * margin)
    height = int(bounds['max_y'] - bounds['min_y'] + 2 * margin)

    dwg = svgwrite.Drawing(output_file, profile='tiny', size=(width, height))

    def draw_node(node):
        for child in node.children:
            draw_node(child)

        abs_x = node.x - bounds['min_x'] + margin
        abs_y = node.y - bounds['min_y'] + margin

        dwg.add(dwg.rect(insert=(abs_x, abs_y), size=(node.width, node.height), fill='white', stroke='none'))

        for i, line in enumerate(node.text_lines):
            text_x = abs_x + node.width / 2
            line_y = abs_y + (text_margin_y * vertical_compression_ratio) + (i + 1) * font_size

            text_attrs = {
                "insert": (text_x, line_y),
                "text_anchor": "middle",
                "font_size": f"{font_size}px"
            }

            fmt = get_node_format(node.depth, node.is_leaf, node_text_formats)
            if fmt:
                text_attrs.update(fmt)

            valid_svg_text_attrs = {"insert", "text_anchor", "font_size", "fill", "font_style", "font_weight",
                                    "font_family"}
            filtered_attrs = {k: v for k, v in text_attrs.items() if k in valid_svg_text_attrs}
            tspan_attrs = {k: v for k, v in filtered_attrs.items() if k not in {"text_anchor", "insert"}}

            insert = filtered_attrs.pop("insert", (text_x, line_y))
            text_element = dwg.text('', insert=insert, **filtered_attrs)

            if i == 0 and node.wbs_label:
                code = node.wbs_label + ":"
                text_element.add(dwg.tspan(code, font_weight="bold", **tspan_attrs))
                rest = line[len(code):].lstrip() if line.startswith(code) else line
                text_element.add(dwg.tspan(" " + rest, **tspan_attrs))
            else:
                text_element.add(dwg.tspan(line, **tspan_attrs))

            dwg.add(text_element)

        north_x = abs_x + node.width / 2
        north_y = abs_y
        south_x = abs_x + node.width / 2
        south_y = abs_y + node.height

        if node.children:
            child_positions = []
            for child in node.children:
                child_abs_x = child.x - bounds['min_x'] + margin
                child_abs_y = child.y - bounds['min_y'] + margin
                child_x = child_abs_x + child.width / 2
                child_y = child_abs_y
                child_positions.append((child_x, child_y))

            min_x = min(x for x, _ in child_positions)
            max_x = max(x for x, _ in child_positions)
            mid_y = (south_y + child_positions[0][1]) / 2

            dwg.add(dwg.line((south_x, south_y), (south_x, mid_y), stroke='black'))
            dwg.add(dwg.line((min_x, mid_y), (max_x, mid_y), stroke='black'))

            for child_x, child_y in child_positions:
                dwg.add(dwg.line((child_x, child_y), (child_x, mid_y), stroke='black'))

    draw_node(root)
    dwg.save()


from pptx import Presentation
from pptx.enum.shapes import MSO_CONNECTOR
from pptx.util import Inches, Pt
from pptx.enum.shapes import MSO_SHAPE
from pptx.dml.color import RGBColor


def draw_tree_pptx(root, output_file_pptx, font_size=12):
    from pptx.util import Inches, Pt
    from pptx import Presentation

    prs = Presentation()
    # Set slide size to A3 (landscape)
    prs.slide_width = Inches(16.5)
    prs.slide_height = Inches(11.7)
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    scale = 0.01  # SVG unit to inches

    def draw_node_pptx(node):
        for child in node.children:
            draw_node_pptx(child)

        left = Inches(node.x * scale)
        top = Inches(node.y * scale)
        width = Inches(node.width * scale)
        height = Inches(node.height * scale)

        text = "\n".join(node.text_lines)
        box = slide.shapes.add_textbox(left, top, width, height)
        frame = box.text_frame
        frame.clear()
        for line in node.text_lines:
            p = frame.add_paragraph()
            p.text = line
            p.font.size = Pt(font_size)
            p.font.name = 'Arial'

        # Draw ordinary lines from parent to children
        if node.children:
            for child in node.children:
                parent_x = (node.x + node.width / 2) * scale
                parent_y = (node.y + node.height) * scale
                child_x = (child.x + child.width / 2) * scale
                child_y = (child.y) * scale

                line = slide.shapes.add_connector(
                    MSO_CONNECTOR.STRAIGHT,
                    Inches(parent_x), Inches(parent_y),
                    Inches(child_x), Inches(child_y)
                )
                line.line.color.rgb = RGBColor(0, 0, 0)
                line.line.width = Pt(1)

    draw_node_pptx(root)
    prs.save(output_file_pptx)


if __name__ == '__main__':
    input_file = "input_long.txt"
    output_file = "output.svg"

    tree_root, config = parse_tree(input_file)
    WBSCode = config.get("WBSCode", True)
    WBSPrefixes = config.get("WBSPrefixes", [])
    NodeTextFormats = config.get("NodeTextFormats", [])
    horizontal_compression_ratio = config.get("horizontal_compression_ratio", 1.0)
    vertical_compression_ratio = config.get("vertical_compression_ratio", 1.0)
    target_node_wbs = config.get("target_node_wbs", None)

    if WBSCode:
        assign_wbs_codes(tree_root, wbsprefixes=WBSPrefixes)

    render_root = tree_root
    if target_node_wbs:
        found = find_target_node_by_wbs(tree_root, target_node_wbs)
        if found:
            render_root = found
        else:
            print(f"Warning: target_node_wbs '{target_node_wbs}' not found. Rendering full tree.")

    assign_positions(render_root, target_aspect_ratio=3 / 11, horizontal_compression_ratio=horizontal_compression_ratio,
                     vertical_compression_ratio=vertical_compression_ratio)
    draw_tree(render_root, output_file, node_text_formats=NodeTextFormats)
    print(f"Tree diagram saved to {output_file}")

    output_file_pptx = output_file.replace(".svg", ".pptx")
    draw_tree_pptx(render_root, output_file_pptx, font_size=9)
    print(f"PPTX file saved to {output_file_pptx}")
