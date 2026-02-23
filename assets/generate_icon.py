#!/usr/bin/env python3
"""
生成 AudioValidator 应用图标 (.icns)
使用 Pillow 绘制图标，iconutil 转换为 macOS .icns 格式

用法: python3 assets/generate_icon.py
依赖: pip3 install Pillow
"""

import math
import os
import shutil
import subprocess
import sys

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("需要安装 Pillow: pip3 install Pillow")
    sys.exit(1)


def draw_icon(size: int) -> Image.Image:
    """绘制指定尺寸的图标"""
    img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    center = size / 2
    radius = size * 0.45
    padding = size * 0.05

    # 圆形背景 - 渐变效果（从深蓝到青色）
    for y in range(size):
        for x in range(size):
            dx = x - center
            dy = y - center
            dist = math.sqrt(dx * dx + dy * dy)
            if dist <= radius:
                # 从左上到右下的渐变
                t = (x + y) / (2 * size)
                # 深蓝 #1a237e -> 青色 #00897b
                r = int(26 * (1 - t) + 0 * t)
                g = int(35 * (1 - t) + 137 * t)
                b = int(126 * (1 - t) + 123 * t)
                # 边缘抗锯齿
                if dist > radius - 1.5:
                    alpha = max(0, min(255, int(255 * (radius - dist) / 1.5)))
                else:
                    alpha = 255
                img.putpixel((x, y), (r, g, b, alpha))

    # 绘制音频波形（白色）
    wave_color = (255, 255, 255, 230)
    bar_width = max(2, int(size * 0.06))
    gap = max(1, int(size * 0.03))
    # 波形条的相对高度
    heights = [0.25, 0.45, 0.7, 1.0, 0.8, 0.55, 0.35, 0.6, 0.9, 0.5, 0.3]
    total_width = len(heights) * bar_width + (len(heights) - 1) * gap
    start_x = center - total_width / 2
    max_bar_height = radius * 1.1

    for i, h in enumerate(heights):
        bx = start_x + i * (bar_width + gap)
        bar_h = max_bar_height * h * 0.55
        by_top = center - bar_h / 2
        by_bot = center + bar_h / 2
        # 圆角矩形效果
        r_corner = bar_width / 2
        draw.rounded_rectangle(
            [bx, by_top, bx + bar_width, by_bot],
            radius=r_corner,
            fill=wave_color,
        )

    # 绘制右下角绿色对勾徽章
    badge_radius = size * 0.16
    badge_cx = center + radius * 0.6
    badge_cy = center + radius * 0.6

    # 绿色圆形背景
    draw.ellipse(
        [badge_cx - badge_radius, badge_cy - badge_radius,
         badge_cx + badge_radius, badge_cy + badge_radius],
        fill=(76, 175, 80, 255),
        outline=(255, 255, 255, 255),
        width=max(1, int(size * 0.015)),
    )

    # 白色对勾
    check_size = badge_radius * 0.55
    cx, cy = badge_cx, badge_cy
    check_width = max(2, int(size * 0.025))
    # 对勾的三个点
    p1 = (cx - check_size * 0.5, cy)
    p2 = (cx - check_size * 0.1, cy + check_size * 0.4)
    p3 = (cx + check_size * 0.5, cy - check_size * 0.35)
    draw.line([p1, p2], fill=(255, 255, 255, 255), width=check_width)
    draw.line([p2, p3], fill=(255, 255, 255, 255), width=check_width)

    return img


def main():
    # 确定输出路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    iconset_dir = os.path.join(script_dir, 'AudioValidator.iconset')
    icns_path = os.path.join(script_dir, 'icon.icns')

    # 清理旧文件
    if os.path.exists(iconset_dir):
        shutil.rmtree(iconset_dir)
    os.makedirs(iconset_dir)

    # macOS iconset 需要的尺寸
    sizes = [
        (16, 1), (16, 2),
        (32, 1), (32, 2),
        (128, 1), (128, 2),
        (256, 1), (256, 2),
        (512, 1), (512, 2),
    ]

    for base_size, scale in sizes:
        actual_size = base_size * scale
        icon = draw_icon(actual_size)
        if scale == 1:
            filename = f'icon_{base_size}x{base_size}.png'
        else:
            filename = f'icon_{base_size}x{base_size}@{scale}x.png'
        icon.save(os.path.join(iconset_dir, filename))
        print(f'  生成 {filename} ({actual_size}x{actual_size})')

    # 使用 iconutil 转换为 .icns
    print('>>> 转换为 .icns ...')
    result = subprocess.run(
        ['iconutil', '-c', 'icns', iconset_dir, '-o', icns_path],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        print(f'iconutil 失败: {result.stderr}')
        sys.exit(1)

    # 清理 iconset 目录
    shutil.rmtree(iconset_dir)
    print(f'>>> 图标已生成: {icns_path}')


if __name__ == '__main__':
    main()
