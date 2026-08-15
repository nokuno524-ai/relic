"""TikZ backend — generate compilable LaTeX/TikZ from FlatIR."""

from __future__ import annotations

import re

from ..ir import FlatIR
from ..objects import ArrowObject, ObjType
from ..themes import get_theme

_OBJ_TYPE_TO_TIKZ = {
    ObjType.BOX: "rectangle",
    ObjType.CIRCLE: "circle",
    ObjType.DIAMOND: "diamond",
    ObjType.ELLIPSE: "ellipse",
    ObjType.CONTAINER: "rectangle",
    ObjType.IMAGE: "rectangle",
    ObjType.ML_ADD: "circle",
    ObjType.ML_MULTIPLY: "circle",
    ObjType.ML_CONCAT: "rectangle",
    ObjType.ML_SOFTMAX: "rectangle",
    ObjType.ML_DROPOUT: "rectangle",
    ObjType.TENSOR3D: "rectangle",
}

# Regex patterns for math mode detection
_MATH_SYMBOLS = re.compile(
    r"(?<!\$)("  # not already in math mode
    r"\\(?:alpha|beta|gamma|delta|epsilon|zeta|eta|theta|iota|kappa|lambda|mu|nu|xi|pi|rho|sigma|tau|upsilon|phi|chi|psi|omega"
    r"|sum|int|prod|frac|sqrt|infty|partial|nabla)"
    r"|(?<![A-Za-z])\w+[_^]\w+"  # x_i, x^2, etc. (word_subscript/superscript)
    r")(?!\$)"
)

# Simpler approach: find individual math tokens
_MATH_TOKEN = re.compile(
    r"\\(?:alpha|beta|gamma|delta|epsilon|zeta|eta|theta|iota|kappa|lambda|mu|nu|xi|pi|rho|sigma|tau|upsilon|phi|chi|psi|omega"
    r"|sum|int|prod|frac|sqrt|infty|partial|nabla)"
    r"|(?<![A-Za-z\\])\b[a-zA-Z]\w*[_^][a-zA-Z0-9{}\w]*"
)


def _has_math_mode(label: str) -> bool:
    """Check if the label already contains $...$ math delimiters."""
    return '$' in label


def _wrap_math(label: str) -> str:
    """Detect math symbols in a label and wrap them in $...$."""
    if not label:
        return label

    # If label already has $ delimiters, leave it alone
    if _has_math_mode(label):
        return label

    # Find all math tokens and their positions
    matches = list(_MATH_TOKEN.finditer(label))
    if not matches:
        return label

    # Work backwards to preserve positions
    result = label
    for m in reversed(matches):
        token = m.group()
        start, end = m.start(), m.end()
        # Check if already inside $...$
        before = result[:start]
        # Count unescaped $ signs before this position
        dollar_count = before.count("$") - before.count("\\$")
        if dollar_count % 2 == 0:
            # Not in math mode, wrap it
            result = result[:start] + "$" + token + "$" + result[end:]

    return result


def generate_tikz(ir: FlatIR) -> str:
    """Generate TikZ code from the flat IR.

    Args:
        ir: The FlatIR output from the resolver.

    Returns:
        String containing the compiled TikZ document.
    """
    theme = get_theme(ir.theme)
    lines: list[str] = []

    # Preamble
    lines.append(r"\documentclass[border=2mm]{standalone}")
    lines.append(r"\usepackage{amsmath}")
    lines.append(r"\usepackage{tikz}")
    # Detect if we need shadows.blur library
    needs_shadow = any(obj.shadow for obj in ir.objects.values())
    
    lines.append(r"\usetikzlibrary{arrows.meta, positioning, calc, fit, backgrounds}")
    if needs_shadow:
        lines[-1] = r"\usetikzlibrary{arrows.meta, positioning, calc, fit, backgrounds, shadows.blur}"
    lines.append("")
    lines.append(r"\begin{document}")
    lines.append(r"\begin{tikzpicture}[")

    # Style definitions (Fix 2 + Fix 6)
    lines.append("    font=\\small,")
    lines.append("    >=Stealth,")
    lines.append("    relicbox/.style={rectangle, draw, rounded corners=2pt, minimum width=25mm, minimum height=8mm, align=center},")
    lines.append("    reliccircle/.style={draw, circle, minimum size=10mm, align=center, fill=white},")
    lines.append("    relicarrow/.style={->, thick, >=Stealth, shorten >=1mm},")
    lines.append("    container/.style={draw=gray, dashed, fill=gray!5, rounded corners=4pt, inner sep=4mm}")
    lines.append("  ]")

    # Define theme colors
    for name, color in theme.colors.items():
        lines.append(f"  \\definecolor{{{name}}}{{HTML}}{{{_color_to_hex(color)}}}")

    lines.append("")

    # Separate containers and non-container objects
    non_containers = [(name, obj) for name, obj in ir.objects.items()
                      if obj.obj_type != ObjType.CONTAINER]

    # Topologically sort nodes so that referenced nodes come before referencing nodes
    # Build dependency graph from pos_reference with cycle detection
    nc_dict = {name: obj for name, obj in non_containers}
    visited = set()
    sorted_nodes = []
    in_stack = set()
    cycle_breaks = set()

    def visit(name):
        if name in visited:
            return
        if name in in_stack:
            # Cycle detected — mark for reference removal
            cycle_breaks.add(name)
            return
        in_stack.add(name)
        obj = nc_dict.get(name)
        if obj and obj.pos_reference and obj.pos_reference in nc_dict:
            visit(obj.pos_reference)
        if name not in visited:
            visited.add(name)
            sorted_nodes.append(name)

    for name, obj in non_containers:
        visit(name)

    non_containers = [(name, nc_dict[name]) for name in sorted_nodes]

    # For nodes involved in cycles, assign absolute positioning from resolver geometry
    # This avoids placing them at the origin when they were correctly positioned internally
    for name, obj in non_containers:
        if name in cycle_breaks and (abs(obj.x) > 0.01 or abs(obj.y) > 0.01):
            # Use absolute positioning from the resolver's geometry
            obj.pos_direction = "at"
            obj.pos_reference = ""
            obj.pos_distance = 0

    # Re-sort: anchor nodes first, then referenced nodes in dependency order
    anchor_nodes = [(n, o) for n, o in non_containers if not o.pos_reference]
    ref_nodes = [(n, o) for n, o in non_containers if o.pos_reference]
    non_containers = anchor_nodes + ref_nodes

    # Find the anchor node (first non-container with no positioning metadata)
    anchor_name = None
    positioned_names: set[str] = set()
    for name, obj in non_containers:
        if not obj.pos_direction and not obj.pos_reference:
            anchor_name = name
            break

    # Draw objects with relative positioning
    for name, obj in non_containers:
        shape = _OBJ_TYPE_TO_TIKZ.get(obj.obj_type, "rectangle")

        # Determine style
        if obj.obj_type == ObjType.BOX:
            style = "relicbox"
        elif obj.obj_type == ObjType.CIRCLE:
            style = "reliccircle"
        else:
            style_parts = [shape, "draw", "align=center"]
            style = ", ".join(style_parts)

        # Handle fill override
        if obj.fill:
            resolved = theme.resolve_color(obj.fill)
            if '!' in resolved:
                base, intensity = resolved.split('!', 1)
                style += f", fill={base}!15, draw={base}!{intensity}"
            else:
                style += f", fill={resolved}!15, draw={resolved}!70"

        # Handle shadow
        if obj.shadow:
            style += ", blur shadow={shadow blur steps=5, shadow opacity=10}"

        # Handle image type
        if obj.obj_type == ObjType.IMAGE:
            img_opts = ["inner sep=0pt"]
            if obj.image_width:
                img_opts.append(f"width={obj.image_width}")
            img_cmd = f"\\includegraphics[{', '.join(img_opts)}]{{{obj.src}}}"
            if obj.pos_direction and obj.pos_reference:
                dist = f"{obj.pos_distance:.0f}mm" if obj.pos_distance > 0 else ""
                lines.append(f"  \\node[inner sep=0pt, {obj.pos_direction}={dist} of {obj.pos_reference}] ({name}) {{{img_cmd}}};")
            else:
                lines.append(f"  \\node[inner sep=0pt] ({name}) {{{img_cmd}}};")
            continue

        # Handle ML components
        ml_style, ml_label = _ml_component_style(obj.obj_type)
        if ml_style is not None:
            if obj.pos_direction and obj.pos_reference:
                dist = f"{obj.pos_distance:.0f}mm" if obj.pos_distance > 0 else ""
                lines.append(f"  \\node[{ml_style}, {obj.pos_direction}={dist} of {obj.pos_reference}] ({name}) {{{ml_label}}};")
            else:
                lines.append(f"  \\node[{ml_style}] ({name}) {{{ml_label}}};")
            continue

        label = _format_label(obj.label if obj.label else name)

        # Opacity
        opacity_part = ""
        if obj.opacity > 0:
            opacity_part = f", opacity={obj.opacity}, fill opacity={obj.opacity}"

        # Positioning: use relative positioning everywhere except anchor
        if obj.pos_direction == "at":
            # Absolute positioning from resolver geometry (cycle-broken nodes)
            lines.append(f"  \\node[{style}{opacity_part}] at ({obj.x:.1f}mm, {obj.y:.1f}mm) ({name}) {{{label}}};")
        elif obj.pos_direction and obj.pos_reference:
            # Always use relative positioning — the geometry solver
            # already computed correct positions
            dist = f"{obj.pos_distance:.0f}mm" if obj.pos_distance > 0 else ""
            lines.append(f"  \\node[{style}, {obj.pos_direction}={dist} of {obj.pos_reference}{opacity_part}] ({name}) {{{label}}};")
        else:
            # Anchor node at origin
            lines.append(f"  \\node[{style}{opacity_part}] ({name}) {{{label}}};")

    lines.append("")

    # Draw tensor3D depth effects
    tensor3d_nodes = [(name, obj) for name, obj in non_containers if obj.obj_type == ObjType.TENSOR3D]
    if tensor3d_nodes:
        lines.append("  % Tensor3D depth effects")
        for name, obj in tensor3d_nodes:
            d = obj.depth
            lines.append(f"  \\begin{{scope}}")
            lines.append(f"    \\fill[fill=blue!5, draw=blue!30] ([xshift={d:.1f}mm, yshift={d:.1f}mm]{name}.south west) rectangle ([xshift={d:.1f}mm, yshift={d:.1f}mm]{name}.north east);")
            lines.append(f"  \\end{{scope}}")
        lines.append("")

    # Draw annotations
    has_annotations = any(obj.annotations for _, obj in non_containers)
    if has_annotations:
        lines.append("  % Annotations")
        for name, obj in non_containers:
            for direction, text in obj.annotations.items():
                pos_map = {"top": "above=1mm", "bottom": "below=1mm", "left": "left=1mm", "right": "right=1mm"}
                pos = pos_map.get(direction, "above=1mm")
                lines.append(f"  \\node[{pos} of {name}, font=\\scriptsize] {{{_format_label(text)}}};")
        lines.append("")

    # Fix 3: Visual container grouping
    container_meta = ir.container_meta
    if container_meta:
        lines.append("  % Container grouping")
        lines.append(r"  \begin{scope}[on background layer]")
        for cname, (layout, label, children) in container_meta.items():
            if not children:
                continue
            fit_nodes = " ".join(f"({c})" for c in children)
            label_part = ""
            if label:
                label_part = f", label={{[anchor=south]above:{_format_label(label)}}}"
            elif cname and not cname.startswith('_'):
                # Use container name as label if no explicit label
                label_part = f", label={{[anchor=south]above:{_format_label(cname)}}}"
            lines.append(f"    \\node[container, fit={fit_nodes}{label_part}] ({cname}) {{}};")
        lines.append(r"  \end{scope}")
        lines.append("")

    # Container stack visualization
    for cname, obj in ir.objects.items():
        if obj.obj_type != ObjType.CONTAINER or obj.stack_count <= 0:
            continue
        # Get the fit children for this container
        cmeta = ir.container_meta
        if cname not in cmeta:
            continue
        layout, label, children = cmeta[cname]
        if not children:
            continue
        fit_nodes = " ".join(f"({c})" for c in children)
        label_part = ""
        if label:
            label_part = f", label={{[anchor=south]above:{_format_label(label)}}}"

        lines.append("  % Stack visualization for " + cname)
        lines.append(r"  \begin{scope}[on background layer]")
        for i in range(obj.stack_count - 1, 0, -1):
            off = i * 2
            opacity = 0.2 + 0.2 * (obj.stack_count - 1 - i) / max(obj.stack_count - 1, 1)
            lines.append(f"    \\node[container, opacity={opacity:.2f}, fit={fit_nodes}{label_part}, shift={{({off}mm, {off}mm)}}] at ({cname}) {{}};")
        lines.append(r"  \end{scope}")
        if obj.stack_label:
            lines.append(f"  \\node[above right=1mm of {cname}.north east, font=\\small] {{{_format_label(obj.stack_label)}}};")
        lines.append("")

    # Fix 4: Flow arrows (auto-generate for flow-v and flow-h containers)
    flow_arrows: list[tuple[str, str]] = []
    for cname, (layout, label, children) in container_meta.items():
        if layout == "flow-v":
            for i in range(len(children) - 1):
                flow_arrows.append((children[i], children[i + 1]))

    if flow_arrows:
        lines.append("  % Flow arrows")
        for src, tgt in flow_arrows:
            lines.append(f"  \\draw[relicarrow] ({src}) -- ({tgt});")
        lines.append("")

    # Draw explicit arrows
    for arrow in ir.arrows:
        style_parts = ["relicarrow"]
        if arrow.style == "dashed":
            style_parts.append("dashed")
        elif arrow.style == "dotted":
            style_parts.append("dotted")

        style = ", ".join(style_parts)

        # Label with position
        label_part = ""
        if arrow.label:
            float_pos = float(arrow.label_pos)
            pos_desc = "midway"
            if float_pos < 0.4:
                pos_desc = "near start"
            elif float_pos > 0.6:
                pos_desc = "near end"
            label_part = f" node[{pos_desc}, above, font=\\small] {{{_format_label(arrow.label)}}}"

        # Build source/target references with anchors
        src_ref = f"({arrow.source}{_anchor_to_tikz(arrow.source_anchor) if arrow.source_anchor else ''})"
        tgt_ref = f"({arrow.target}{_anchor_to_tikz(arrow.target_anchor) if arrow.target_anchor else ''})"

        if arrow.waypoints:
            # Determine routing type from waypoints
            wp_types = {wp.type for wp in arrow.waypoints}

            if "l-bend-h" in wp_types:
                # L-bend: horizontal then vertical → -|
                lines.append(f"  \\draw[{style}] {src_ref} -| {tgt_ref}{label_part};")
            elif "l-bend-v" in wp_types:
                # L-bend: vertical then horizontal → |-
                lines.append(f"  \\draw[{style}] {src_ref} |- {tgt_ref}{label_part};")
            elif "control" in wp_types:
                # Bezier with relational control points
                ctrls = []
                for wp in arrow.waypoints:
                    if wp.type != "control":
                        continue
                    ctrls.append(_waypoint_to_tikz(wp))
                ctrl_str = " and ".join(ctrls)
                lines.append(f"  \\draw[{style}] {src_ref} .. controls ({ctrl_str}) .. {tgt_ref}{label_part};")
            else:
                # Z-bend or multi-segment
                z_escapes = [wp for wp in arrow.waypoints if wp.type == "z-bend-escape"]
                if z_escapes:
                    # Z-bend: source → ++offset → -| → target
                    wp = z_escapes[0]
                    if abs(wp.y_offset) > 0.01:
                        sign = '-' if wp.y_offset > 0 else '+'
                        lines.append(f"  \\draw[{style}] {src_ref} -- ++(0, {sign}{abs(wp.y_offset):.1f}mm) -| {tgt_ref}{label_part};")
                    else:
                        lines.append(f"  \\draw[{style}] {src_ref} -| {tgt_ref}{label_part};")
                else:
                    wp_parts = " -- ".join(_waypoint_to_tikz(wp) for wp in arrow.waypoints)
                    lines.append(f"  \\draw[{style}] {src_ref} -- {wp_parts} -- {tgt_ref}{label_part};")
        elif arrow.route == "bezier":
            # Calculate angles based on relative position
            src_obj = ir.objects.get(arrow.source)
            tgt_obj = ir.objects.get(arrow.target)
            out_angle, in_angle = _bezier_angles(src_obj, tgt_obj)
            lines.append(f"  \\draw[{style}] ({arrow.source}) to[out={out_angle}, in={in_angle}] ({arrow.target}){label_part};")
        elif arrow.route == "orthogonal":
            src_obj = ir.objects.get(arrow.source)
            tgt_obj = ir.objects.get(arrow.target)
            connector = _orthogonal_connector(src_obj, tgt_obj)
            lines.append(f"  \\draw[{style}] ({arrow.source}) {connector} ({arrow.target}){label_part};")
        else:
            lines.append(f"  \\draw[{style}] ({arrow.source}) -- ({arrow.target}){label_part};")

    # Callouts (zoom trapezoids)
    for co in ir.callouts:
        lines.append(f"  % Callout: {co.source} -> {co.target}")
        draw_style = co.style if co.style else "dashed"
        lines.append(f"  \\fill[{co.fill}, draw=gray!50, {draw_style}, rounded corners=2pt]")
        lines.append(f"    ({co.source}.north east) -- ({co.target}.north west)")
        lines.append(f"    -- ({co.target}.south west) -- ({co.source}.south east) -- cycle;")
    if ir.callouts:
        lines.append("")

    # Bus routing: group arrows by target with route=bus
    bus_targets: dict[str, list[ArrowObject]] = {}
    for arrow in ir.arrows:
        if arrow.route == "bus" and arrow.target not in bus_targets:
            bus_targets.setdefault(arrow.target, [])
        if arrow.route == "bus":
            bus_targets[arrow.target].append(arrow)

    for target, bus_arrows in bus_targets.items():
        if len(bus_arrows) < 2:
            continue
        lines.append("  % Bus routing to " + target)
        # Compute trunk midpoint Y
        src_ys = []
        for ba in bus_arrows:
            src_obj = ir.objects.get(ba.source)
            if src_obj:
                src_ys.append(src_obj.y)
        tgt_obj = ir.objects.get(target)
        if not tgt_obj or not src_ys:
            continue
        trunk_y_offset = -4.0  # mm below sources
        # Draw segments from each source to a common point above target
        for ba in bus_arrows:
            src_anchor = f"{ba.source}.south" if ba.source in ir.objects else ba.source
            lines.append(f"  \\draw[thick, draw=gray!70, rounded corners=2pt] ({src_anchor}) -- ++(0, {trunk_y_offset:.1f}mm) -| ({tgt_obj.x - tgt_obj.width/2 + tgt_obj.width * (bus_arrows.index(ba) + 1) / (len(bus_arrows) + 1):.1f}mm, {tgt_obj.y + tgt_obj.height/2 + 2:.1f}mm) -- ({target}.north);")
        # Remove these arrows from the already-drawn list by checking they have route=bus
        # (they were drawn above as regular arrows too — that's OK, the bus draws override)
        lines.append("")

    lines.append("")
    lines.append(r"\end{tikzpicture}")
    lines.append(r"\end{document}")

    return "\n".join(lines) + "\n"


def _format_label(label: str) -> str:
    """Format a label: wrap math, escape LaTeX."""
    LINEBREAK = '\x00LB\x00'
    # Handle double-backslash-n first (source: \\n = 3 actual chars)
    label = label.replace('\\\\n', LINEBREAK)
    # Then single-backslash-n (source: \n = 2 actual chars)
    label = label.replace('\\n', LINEBREAK)
    # Then actual newlines
    label = label.replace('\n', LINEBREAK)
    if _has_math_mode(label):
        result = _escape_latex(label)
    else:
        result = _escape_latex(_wrap_math(label))
    # Replace placeholder with LaTeX line break
    result = result.replace(LINEBREAK, '\\\\')
    return result


def _escape_latex(text: str) -> str:
    """Escape special LaTeX characters, but preserve backslash commands for math."""
    # Don't escape backslashes that are part of LaTeX commands
    # We need to be careful: only escape bare special chars
    # Strategy: protect \command sequences, then escape remaining specials
    result = []
    i = 0
    while i < len(text):
        if text[i] == '\\' and i + 1 < len(text) and text[i + 1].isalpha():
            # LaTeX command like \alpha — keep as-is
            j = i + 1
            while j < len(text) and text[j].isalpha():
                j += 1
            result.append(text[i:j])
            i = j
        elif text[i] == '_':
            # Check if we're inside $...$ — if so, keep as-is
            # Count $ before this position
            before = text[:i]
            dollar_count = before.count('$')
            if dollar_count % 2 == 1:
                result.append('_')
            else:
                result.append('\\_')
            i += 1
        elif text[i] == '%':
            result.append('\\%')
            i += 1
        else:
            result.append(text[i])
            i += 1
    return ''.join(result)


def _color_to_hex(color: str) -> str:
    """Try to convert color spec to hex."""
    # Already a hex color
    if color.startswith('#'):
        return color[1:]
    color_map = {
        "blue!70": "3366CC",
        "red!70": "CC3333",
        "green!70": "339933",
        "orange!70": "E68A00",
        "purple!70": "9933CC",
        "gray!10": "E6E6E6",
        "white": "FFFFFF",
        "black": "000000",
        "gray!70!black": "4D4D4D",
    }
    return color_map.get(color, "333333")


def _ml_component_style(obj_type) -> tuple[str | None, str]:
    """Return (tikz_style, label) for ML component types, or (None, '') for non-ML types."""
    from ..objects import ObjType
    if obj_type == ObjType.ML_ADD:
        return "circle, draw, minimum size=8mm, inner sep=0pt", r"$\oplus$"
    if obj_type == ObjType.ML_MULTIPLY:
        return "circle, draw, minimum size=8mm, inner sep=0pt", r"$\otimes$"
    if obj_type == ObjType.ML_CONCAT:
        return "rectangle, draw, fill=blue!10, minimum width=10mm, minimum height=12mm, rounded corners=2pt", "Concat"
    if obj_type == ObjType.ML_SOFTMAX:
        return "rectangle, draw, fill=purple!20, rounded corners=4pt, minimum width=25mm, minimum height=8mm", "Softmax"
    if obj_type == ObjType.ML_DROPOUT:
        return "rectangle, draw, fill=orange!10, minimum width=20mm, minimum height=8mm, rounded corners=2pt", "Dropout"
    return None, ""


def _waypoint_to_tikz(wp) -> str:
    """Convert a Waypoint to TikZ coordinate syntax."""
    if wp.type == "control" and wp.mid_source and wp.mid_target:
        # Midpoint between two objects with offset
        src_anchor = _anchor_to_tikz(wp.mid_source) if '.' not in wp.mid_source else ''
        # Use object names directly; calc handles the rest
        if abs(wp.x_offset) > 0.01 or abs(wp.y_offset) > 0.01:
            return f"$({wp.mid_source})!{wp.mid_fraction:.1f}!({wp.mid_target}) + ({wp.x_offset:.1f}mm, {wp.y_offset:.1f}mm)$"
        return f"$({wp.mid_source})!{wp.mid_fraction:.1f}!({wp.mid_target})$"
    elif wp.ref_object:
        # Offset from an object's anchor
        shifts = []
        if abs(wp.x_offset) > 0.01:
            shifts.append(f"xshift={wp.x_offset:.1f}mm")
        if abs(wp.y_offset) > 0.01:
            shifts.append(f"yshift={wp.y_offset:.1f}mm")
        if shifts:
            return f"([{', '.join(shifts)}]{wp.ref_object})"
        return f"({wp.ref_object})"
    else:
        # Fallback: absolute coordinates (shouldn't happen in new code)
        return f"({wp.x:.2f}, {wp.y:.2f})"


def _bezier_angles(src_obj, tgt_obj) -> tuple[int, int]:
    """Calculate out/in angles for bezier arrows based on relative positions.
    
    Uses y-down coordinates: dy > 0 means target is below source,
    so arrow goes downward (out=270, in=90).
    """
    if src_obj is None or tgt_obj is None:
        return 0, 180
    dx = tgt_obj.x - src_obj.x
    dy = tgt_obj.y - src_obj.y
    if abs(dx) >= abs(dy):
        # Primarily horizontal
        if dx >= 0:
            return 0, 180
        else:
            return 180, 0
    else:
        # Primarily vertical — resolver uses y-up convention (more negative = lower)
        # dy < 0 means target is below source → downward arrow → out=270, in=90
        if dy <= 0:
            return 270, 90
        else:
            return 90, 270


def _anchor_to_tikz(anchor: str) -> str:
    """Map anchor direction to TikZ anchor suffix.
    
    The resolver uses y-down coordinates internally:
    - 'top' (y + h/2) is the visual bottom → TikZ .south
    - 'bottom' (y - h/2) is the visual top → TikZ .north
    
    Numeric anchors (from bus routing) are passed through as-is.
    """
    if anchor and anchor.lstrip('-').isdigit():
        return f".{anchor}"
    return {
        "right": ".east",
        "left": ".west",
        "east": ".east",
        "west": ".west",
        "top": ".south",
        "bottom": ".north",
    }.get(anchor, "")


def _orthogonal_connector(src_obj, tgt_obj) -> str:
    """Choose -| or |- based on relative positions."""
    if src_obj is None or tgt_obj is None:
        return "-|"
    dx = abs(tgt_obj.x - src_obj.x)
    dy = abs(tgt_obj.y - src_obj.y)
    if dx >= dy:
        return "-|"  # horizontal first, then vertical
    else:
        return "|-"  # vertical first, then horizontal
