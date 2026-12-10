"""
程序入口 - 企业信息自动收集器
===================================
本模块是程序的启动入口，负责：
- 解析命令行参数
- 显示欢迎信息
- 创建并启动剪贴板监听器
- 优雅处理程序终止
"""

import argparse
import sys

import config
from clipboard_monitor import ClipboardMonitor


def print_welcome_banner():
    """
    打印欢迎横幅
    
    显示程序名称、版本信息和配置摘要，
    让用户在启动时就能了解程序的运行参数。
    """
    separator = config.SEPARATOR_CHAR * config.SEPARATOR_LENGTH

    banner = f"""
{separator}
  _   _  ___  ____  ___   ___ _____
 | | | |/ _ \\/ ___|/ _ \\ / __|_   _|
 | |_| | | | \\___ \\ | | | (__  | |
 |  _  | |_| |___) | |_| |  __| | |
 |_| |_|\\___/|____/ \\___/ \\___| |_|

  企业信息自动收集器 v1.0.0
  数据科学与大数据技术 - 剪贴板监听工具
{separator}
"""
    print(banner)


def print_config_summary():
    """
    打印当前配置摘要
    
    显示关键配置参数的值，帮助用户确认程序是否按预期配置运行。
    """
    separator = "-" * config.SEPARATOR_LENGTH

    summary = f"""
当前配置:
{separator}
  输出文件:       {config.OUTPUT_FILEPATH}
  检查间隔:       {config.CLIPBOARD_CHECK_INTERVAL} 秒
  最小内容长度:   {config.MIN_CONTENT_LENGTH} 字符
  最小关键词匹配: {config.MIN_KEYWORD_MATCHES} 个
  关键词总数:     {len(config.ENTERPRISE_KEYWORDS)} 个
  内容去重:       {'开启' if config.ENABLE_DEDUPLICATION else '关闭'}
  内容清理:       {'开启' if config.ENABLE_CONTENT_CLEANUP else '关闭'}
  日志级别:       {config.LOG_LEVEL}
{separator}
"""
    print(summary)


def parse_arguments():
    """
    解析命令行参数
    
    支持的参数：
    - -o / --output: 指定输出文件路径
    - -i / --interval: 指定剪贴板检查间隔（秒）
    - -v / --verbose: 启用详细日志输出
    
    Returns:
        解析后的命令行参数对象
    """
    parser = argparse.ArgumentParser(
        description="企业信息自动收集器 - 通过监听剪贴板自动保存企业信息",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  python main.py                          使用默认配置启动
  python main.py -o my_data.txt           指定输出文件名
  python main.py -i 1.0                   设置检查间隔为1秒
  python main.py -v                       启用详细日志

使用流程:
  1. 启动程序
  2. 打开天眼查/企查查等网站
  3. 在企业信息页面按 Ctrl+A 全选，Ctrl+C 复制
  4. 程序自动检测并保存企业信息
  5. 按 Ctrl+C 终止程序
        """,
    )

    parser.add_argument(
        "-o",
        "--output",
        type=str,
        default=None,
        help="输出文件路径（默认: companies.txt）",
    )

    parser.add_argument(
        "-i",
        "--interval",
        type=float,
        default=None,
        help="剪贴板检查间隔，单位秒（默认: 0.5）",
    )

    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        default=False,
        help="启用详细日志输出（DEBUG级别）",
    )

    return parser.parse_args()


def apply_arguments(args):
    """
    将命令行参数应用到配置中
    
    命令行参数的优先级高于配置文件，如果用户通过命令行
    指定了参数，则覆盖配置文件中的默认值。
    
    Args:
        args: 解析后的命令行参数对象
    """
    if args.output:
        config.OUTPUT_FILEPATH = args.output

    if args.interval is not None:
        if args.interval <= 0:
            print("错误: 检查间隔必须大于0")
            sys.exit(1)
        config.CLIPBOARD_CHECK_INTERVAL = args.interval

    if args.verbose:
        config.LOG_LEVEL = "DEBUG"


def main():
    """
    主函数 - 程序入口点
    
    执行流程：
    1. 解析命令行参数
    2. 应用参数到配置
    3. 显示欢迎信息和配置摘要
    4. 创建剪贴板监听器实例
    5. 启动监听循环
    6. 捕获异常并优雅退出
    """
    # 解析命令行参数
    args = parse_arguments()

    # 应用命令行参数到配置
    apply_arguments(args)

    # 显示欢迎横幅
    if config.SHOW_WELCOME_BANNER:
        print_welcome_banner()

    # 显示配置摘要
    print_config_summary()

    # 创建剪贴板监听器
    try:
        monitor = ClipboardMonitor()
    except PermissionError:
        print("\n错误: 无法创建输出文件，请检查文件权限。")
        print("提示: 尝试使用 -o 参数指定其他输出路径。")
        sys.exit(1)
    except OSError as e:
        print(f"\n错误: 初始化失败 - {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n错误: 发生未知异常 - {e}")
        sys.exit(1)

    # 启动监听循环
    try:
        monitor.run()
    except KeyboardInterrupt:
        # Ctrl+C 已在 monitor.run() 中处理
        pass
    except Exception as e:
        print(f"\n错误: 程序运行时发生异常 - {e}")
        monitor.print_statistics()
        sys.exit(1)


if __name__ == "__main__":
    main()
