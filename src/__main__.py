"""DRG-PaySwitch 统一入口 - 支持 --cli 和 --api 两种模式"""
import argparse
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))


def main_cli():
    """CLI 模式入口"""
    from src.cli.app import app as cli_app
    cli_app()


def main_api():
    """API 模式入口"""
    import uvicorn
    from src.config import get_config

    config = get_config()
    print(f"启动 DRG-PaySwitch API 服务...")
    print(f"API 地址: http://{config.api_host}:{config.api_port}")
    print(f"文档地址: http://{config.api_host}:{config.api_port}/docs")

    uvicorn.run(
        "src.api.main:app",
        host=config.api_host,
        port=config.api_port,
        reload=False,
        log_level=config.log_level.lower(),
    )


def main_streamlit():
    """Streamlit Web UI 模式入口"""
    import subprocess
    from src.config import get_config

    config = get_config()
    web_app_path = project_root / "web_app" / "main.py"

    if not web_app_path.exists():
        print(f"错误: Streamlit 应用不存在 - {web_app_path}")
        print("请先完成 Web UI 开发任务（Task 23-24）")
        sys.exit(1)

    print(f"启动 DRG-PaySwitch Web UI...")
    print(f"UI 地址: http://localhost:{config.streamlit_port}")

    subprocess.run([
        sys.executable, "-m", "streamlit", "run",
        str(web_app_path),
        "--server.port", str(config.streamlit_port),
        "--server.address", "localhost",
    ])


def main():
    """主入口函数"""
    parser = argparse.ArgumentParser(
        prog="drg-payswitch",
        description="DRG与项目付费最优策略分析器",
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="启动 CLI 交互界面",
    )
    parser.add_argument(
        "--api",
        action="store_true",
        help="启动 FastAPI 服务",
    )
    parser.add_argument(
        "--ui",
        action="store_true",
        help="启动 Streamlit Web UI",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="%(prog)s 0.1.0",
    )

    args = parser.parse_args()

    if args.cli:
        main_cli()
    elif args.api:
        main_api()
    elif args.ui:
        main_streamlit()
    else:
        # 默认启动 CLI
        main_cli()


if __name__ == "__main__":
    main()
