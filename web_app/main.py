"""
DRG-PaySwitch Streamlit Web UI
DRG与项目付费最优策略分析器 Web界面
"""
import streamlit as st
import requests
import json
import time
import pandas as pd
from typing import Optional

# 页面配置
st.set_page_config(
    page_title="DRG-PaySwitch 结算策略分析",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)

# API 地址配置
API_BASE_URL = "http://localhost:8000"

# 初始化 session state
if "analysis_result" not in st.session_state:
    st.session_state.analysis_result = None
if "using_fallback" not in st.session_state:
    st.session_state.using_fallback = False
if "drg_catalog" not in st.session_state:
    st.session_state.drg_catalog = []
if "price_catalog" not in st.session_state:
    st.session_state.price_catalog = []
if "history" not in st.session_state:
    st.session_state.history = []
if "dark_mode" not in st.session_state:
    st.session_state.dark_mode = False
if "price_search_query" not in st.session_state:
    st.session_state.price_search_query = ""


def check_api_health() -> bool:
    """检查 API 服务是否可用"""
    try:
        response = requests.get(f"{API_BASE_URL}/health", timeout=2)
        return response.status_code == 200
    except:
        return False


def load_catalogs():
    """加载 DRG 和价格目录"""
    try:
        response = requests.get(f"{API_BASE_URL}/catalogs?format=full", timeout=5)
        if response.status_code == 200:
            data = response.json()
            st.session_state.drg_catalog = data.get("drg_weights", [])
            st.session_state.price_catalog = data.get("price_catalog", [])
    except Exception as e:
        st.warning(f"无法从 API 加载目录，将使用本地数据")


def filter_price_catalog(query: str) -> list:
    """根据关键词过滤价格目录"""
    if not query:
        return st.session_state.price_catalog
    query_lower = query.lower()
    return [
        item for item in st.session_state.price_catalog
        if query_lower in item.get("item_name", "").lower()
        or query_lower in item.get("item_code", "").lower()
        or query_lower in item.get("category", "").lower()
    ]


def analyze_case(patient_id: str, drg_code: str, orders: list, inpatient_days: int) -> Optional[dict]:
    """调用 API 分析病例"""
    try:
        payload = {
            "patient_id": patient_id,
            "drg_code": drg_code,
            "orders": orders,
            "inpatient_days": inpatient_days,
        }
        response = requests.post(f"{API_BASE_URL}/analyze", json=payload, timeout=30)
        if response.status_code == 200:
            return response.json()
        else:
            st.error(f"分析失败: {response.text}")
            return None
    except requests.exceptions.ConnectionError:
        st.error("无法连接到 API 服务，请确保 FastAPI 服务已启动（运行: python -m src.cli.app serve）")
        return None
    except Exception as e:
        st.error(f"分析请求失败: {str(e)}")
        return None


def batch_analyze_file(file) -> Optional[dict]:
    """批量分析 CSV 文件"""
    try:
        files = {"file": (file.name, file.getvalue(), "text/csv")}
        response = requests.post(f"{API_BASE_URL}/batch-analyze", files=files, timeout=60)
        if response.status_code == 200:
            return response.json()
        else:
            st.error(f"批量分析失败: {response.text}")
            return None
    except requests.exceptions.ConnectionError:
        st.error("无法连接到 API 服务，请确保 FastAPI 服务已启动")
        return None
    except Exception as e:
        st.error(f"批量分析请求失败: {str(e)}")
        return None


def render_result_cards(result: dict):
    """渲染结果卡片"""
    r = result.get("result", {})

    drg_income = r.get("drg_income", 0)
    item_income = r.get("item_income", 0)
    difference = r.get("difference", 0)
    diff_pct = r.get("difference_pct", 0)
    recommended = r.get("recommended_strategy", "未知")
    reason = r.get("reason", "")
    llm_explanation = r.get("llm_explanation", "")
    drg_better = r.get("drg_better", False)
    using_fallback = result.get("using_fallback", False)

    # 三列卡片：DRG收入、项目付费收入、差值
    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric(
            label="🏥 DRG结算收入",
            value=f"¥{drg_income:,.2f}",
            delta="推荐" if recommended == "DRG结算" else None,
            delta_color="normal" if recommended == "DRG结算" else "off",
        )

    with col2:
        st.metric(
            label="💊 项目付费收入",
            value=f"¥{item_income:,.2f}",
            delta="推荐" if recommended == "项目付费" else None,
            delta_color="normal" if recommended == "项目付费" else "off",
        )

    with col3:
        diff_color = "normal" if difference > 0 else ("off" if difference == 0 else "normal")
        st.metric(
            label="⚖️ 收入差值",
            value=f"¥{abs(difference):,.2f}",
            delta=f"{'DRG更优' if drg_better else '项目付费更优'} {abs(diff_pct):.1f}%",
            delta_color=diff_color,
        )

    # 推荐策略标签
    st.divider()

    col1, col2 = st.columns([1, 2])

    with col1:
        if recommended == "DRG结算":
            st.success(f"✅ 推荐策略: **DRG结算**")
        else:
            st.info(f"ℹ️ 推荐策略: **项目付费**")

        if using_fallback:
            st.caption("⚠️ 无 LLM API Key，使用本地模板生成解释")

    with col2:
        st.caption(f"📋 推荐理由: {reason}")

    # LLM 解释
    st.divider()
    st.subheader("💬 LLM 通俗解释")

    if llm_explanation:
        st.info(llm_explanation)
    else:
        st.warning("暂无 LLM 解释")


def render_order_item_row(row_idx: int, default_item: str = "", default_qty: float = 1.0, default_price: float = 0.0):
    """渲染单个医嘱行（不含删除按钮，删除由父组件处理）"""
    cols = st.columns([4, 1, 1])
    with cols[0]:
        item_name = st.text_input(
            "项目名称",
            value=default_item,
            key=f"order_name_{row_idx}",
            placeholder="输入或选择项目",
        )
        # 如果有匹配的目录项目，显示提示
        if item_name and st.session_state.price_catalog:
            matches = [p for p in st.session_state.price_catalog if item_name.lower() in p.get("item_name", "").lower()]
            if matches:
                best_match = matches[0]
                st.caption(f"💡 匹配: {best_match.get('item_name')} ¥{best_match.get('unit_price')}")
    with cols[1]:
        qty = st.number_input(
            "数量",
            min_value=0.1,
            value=float(default_qty),
            key=f"order_qty_{row_idx}",
            step=1.0,
            help="医嘱数量",
        )
    with cols[2]:
        price = st.number_input(
            "单价(元)",
            min_value=0.0,
            value=float(default_price),
            key=f"order_price_{row_idx}",
            step=1.0,
            format="%.2f",
            help="项目单价",
        )
    return {"item_name": item_name, "quantity": qty, "unit_price": price}


def main():
    st.title("🏥 DRG-PaySwitch 结算策略分析器")
    st.caption("对比 DRG 结算与项目付费的医院理论收入，输出最优结算策略建议")

    # 检查 API 状态
    api_available = check_api_health()

    if api_available:
        st.success("✅ API 服务已连接")
        # 尝试加载目录
        if not st.session_state.drg_catalog:
            load_catalogs()
    else:
        st.warning("⚠️ API 服务未连接，Web UI 将直接调用本地引擎（需要配置 ANTHROPIC_API_KEY）")

    st.divider()

    # 侧边栏设置
    with st.sidebar:
        st.header("⚙️ 设置")

        # 深色主题开关
        dark_mode = st.toggle("🌙 深色主题", value=st.session_state.dark_mode)
        if dark_mode != st.session_state.dark_mode:
            st.session_state.dark_mode = dark_mode
            st.rerun()

        # 价格目录搜索
        st.subheader("🔍 价格目录搜索")
        search_query = st.text_input(
            "搜索项目名称/代码",
            value=st.session_state.price_search_query,
            placeholder="例如: 血常规、CT",
            help="输入关键词搜索可用的医疗服务项目",
        )
        if search_query != st.session_state.price_search_query:
            st.session_state.price_search_query = search_query

        filtered_catalog = filter_price_catalog(search_query) if search_query else st.session_state.price_catalog

        if filtered_catalog:
            with st.expander(f"📋 可选项目 ({len(filtered_catalog)}项)", expanded=False):
                for item in filtered_catalog[:20]:  # 最多显示20项
                    st.caption(f"{item.get('item_name', '')} - ¥{item.get('unit_price', 0):.2f}")
                if len(filtered_catalog) > 20:
                    st.caption(f"... 还有 {len(filtered_catalog) - 20} 项")
        elif search_query:
            st.info("未找到匹配的项目")

        st.divider()

        # API 连接状态
        st.caption(f"🔗 API: {'✅ 已连接' if api_available else '❌ 未连接'}")

    # 标签页：单病例分析 / 批量上传 / 历史记录
    tab1, tab2, tab3 = st.tabs(["📋 单病例分析", "📁 批量上传", "📜 历史记录"])

    with tab1:
        with st.form("case_form", clear_on_submit=False):
            st.subheader("病例信息输入")

            # 基本信息
            col1, col2 = st.columns(2)
            with col1:
                patient_id = st.text_input(
                    "患者ID",
                    value="",
                    placeholder="例如: P001",
                    help="输入患者唯一标识符",
                )
            with col2:
                # DRG 代码选择
                drg_options = [d["drg_code"] for d in st.session_state.drg_catalog] if st.session_state.drg_catalog else []
                if drg_options:
                    drg_code = st.selectbox(
                        "DRG病组代码",
                        options=drg_options,
                        index=0,
                        help="从目录中选择 DRG 病组",
                    )
                    # 显示选中 DRG 的名称和权重
                    selected_drg = next((d for d in st.session_state.drg_catalog if d["drg_code"] == drg_code), None)
                    if selected_drg:
                        st.caption(f"病组名称: {selected_drg.get('drg_name', '未知')} | 权重: {selected_drg.get('weight', '?')}")
                else:
                    drg_code = st.text_input(
                        "DRG病组代码",
                        value="",
                        placeholder="例如: FR01",
                        help="输入 DRG 病组代码",
                    )

            inpatient_days = st.number_input(
                "住院天数",
                min_value=1,
                value=7,
                step=1,
                help="住院总天数",
            )

            st.subheader("医嘱明细")

            # 初始化医嘱列表
            if "orders" not in st.session_state:
                st.session_state.orders = [
                    {"item_name": "", "quantity": 1.0, "unit_price": 0.0}
                ]

            # 删除标记处理
            if "order_to_delete" in st.session_state:
                delete_idx = st.session_state.pop("order_to_delete")
                if 0 <= delete_idx < len(st.session_state.orders):
                    st.session_state.orders.pop(delete_idx)
                    if len(st.session_state.orders) == 0:
                        st.session_state.orders = [{"item_name": "", "quantity": 1.0, "unit_price": 0.0}]

            # 渲染医嘱行
            current_orders = []
            order_indices = list(range(len(st.session_state.orders)))
            for idx, order in zip(order_indices, st.session_state.orders):
                order_data = render_order_item_row(
                    idx,
                    default_item=order.get("item_name", ""),
                    default_qty=order.get("quantity", 1.0),
                    default_price=order.get("unit_price", 0.0),
                )
                if order_data["item_name"]:  # 只添加有内容的医嘱
                    current_orders.append(order_data)

            # 添加医嘱按钮
            col1, col2 = st.columns([1, 4])
            with col1:
                if st.form_submit_button("➕ 添加医嘱项目"):
                    st.session_state.orders.append({"item_name": "", "quantity": 1.0, "unit_price": 0.0})
                    st.rerun()

            with col2:
                if st.form_submit_button("🔄 重置医嘱"):
                    st.session_state.orders = [{"item_name": "", "quantity": 1.0, "unit_price": 0.0}]
                    st.rerun()

            st.divider()

            # 提交分析按钮
            submitted = st.form_submit_button("🚀 开始分析", type="primary", use_container_width=True)

            if submitted:
                errors = []
                if not patient_id:
                    errors.append("请输入患者ID")
                elif len(patient_id) > 50:
                    errors.append("患者ID过长（最多50字符）")
                if not drg_code:
                    errors.append("请输入 DRG 病组代码")
                if not current_orders:
                    errors.append("请至少添加一个医嘱项目")
                # 验证价格
                for i, o in enumerate(current_orders):
                    if o["quantity"] <= 0:
                        errors.append(f"第{i+1}个医嘱数量必须大于0")
                    if o["unit_price"] < 0:
                        errors.append(f"第{i+1}个医嘱单价不能为负数")
                if inpatient_days <= 0:
                    errors.append("住院天数必须大于0")

                if errors:
                    for err in errors:
                        st.error(f"❌ {err}")
                else:
                    # 构建 orders 列表
                    orders_payload = []
                    for o in current_orders:
                        # 尝试从价格目录匹配项目代码
                        matched_item = None
                        for item in st.session_state.price_catalog:
                            if o["item_name"] in item.get("item_name", "") or item.get("item_name", "") in o["item_name"]:
                                matched_item = item
                                break
                        orders_payload.append({
                            "item_code": matched_item["item_code"] if matched_item else f"custom_{len(orders_payload)}",
                            "item_name": o["item_name"],
                            "quantity": o["quantity"],
                            "unit_price": o["unit_price"],
                        })

                    with st.spinner("分析中，请稍候..."):
                        result = analyze_case(patient_id, drg_code, orders_payload, inpatient_days)

                    if result:
                        st.session_state.analysis_result = result
                        # 添加到历史
                        st.session_state.history.append({
                            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                            "patient_id": patient_id,
                            "drg_code": drg_code,
                            "result": result,
                        })
                        st.rerun()

        # 显示分析结果
        if st.session_state.analysis_result:
            st.divider()
            st.subheader("📊 分析结果")

            render_result_cards(st.session_state.analysis_result)

    with tab2:
        st.subheader("📁 批量上传分析")
        st.caption("上传包含多个病例的 CSV 文件进行批量分析")

        uploaded_file = st.file_uploader(
            "选择 CSV 文件",
            type=["csv"],
            help="CSV 文件应包含: patient_id, drg_code, orders_json, inpatient_days（可选）列",
        )

        if uploaded_file:
            st.info(f"已选择文件: {uploaded_file.name}")

            # 显示文件预览
            try:
                df_preview = pd.read_csv(uploaded_file)
                st.dataframe(df_preview.head())

                # 验证必需列
                required_cols = ["patient_id", "drg_code", "orders_json"]
                missing_cols = [col for col in required_cols if col not in df_preview.columns]
                if missing_cols:
                    st.error(f"❌ CSV 文件缺少必需列: {', '.join(missing_cols)}")
                    st.stop()
                else:
                    st.success(f"✅ 文件格式验证通过，共 {len(df_preview)} 条记录")
            except Exception as e:
                st.error(f"❌ CSV 预览失败: {str(e)}")
                st.stop()

            if st.button("🚀 开始批量分析", type="primary", use_container_width=True):
                # 重新读取文件内容
                uploaded_file.seek(0)
                with st.spinner("批量分析中，请稍候..."):
                    result = batch_analyze_file(uploaded_file)

                if result:
                    st.success("✅ 批量分析完成！")

                    # 显示汇总统计
                    summary = result.get("summary", {})
                    col1, col2, col3, col4 = st.columns(4)
                    with col1:
                        st.metric("总病例数", summary.get("total", 0))
                    with col2:
                        st.metric("推荐DRG结算", summary.get("recommended_drg", 0))
                    with col3:
                        st.metric("推荐项目付费", summary.get("recommended_item", 0))
                    with col4:
                        avg_diff = summary.get("avg_difference", 0)
                        st.metric("平均差值", f"¥{avg_diff:,.2f}")

                    # 显示详细结果
                    results = result.get("results", [])
                    if results:
                        st.divider()
                        st.subheader("📋 详细结果")

                        results_df = pd.DataFrame([
                            {
                                "患者ID": r.get("patient_id", ""),
                                "DRG代码": r.get("drg_code", ""),
                                "DRG收入": f"¥{r.get('drg_income', 0):,.2f}",
                                "项目付费": f"¥{r.get('item_income', 0):,.2f}",
                                "差值": f"¥{r.get('difference', 0):,.2f}",
                                "推荐策略": r.get("recommended_strategy", ""),
                            }
                            for r in results
                        ])
                        st.dataframe(results_df, use_container_width=True)

                    # 显示错误
                    errors = result.get("errors", [])
                    if errors:
                        st.divider()
                        st.warning(f"⚠️ 有 {len(errors)} 个病例处理失败")
                        error_df = pd.DataFrame(errors)
                        st.dataframe(error_df, use_container_width=True)

        # CSV 格式说明
        with st.expander("📖 CSV 文件格式说明"):
            st.markdown("""
            **CSV 文件应包含以下列：**

            | 列名 | 必填 | 说明 |
            |------|------|------|
            | patient_id | ✅ | 患者唯一标识符 |
            | drg_code | ✅ | DRG 病组代码 |
            | orders_json | ✅ | 医嘱列表（JSON 格式） |
            | inpatient_days | ❌ | 住院天数（默认1） |

            **orders_json 示例：**
            ```json
            [
                {"item_code": "2001", "item_name": "血常规检查", "quantity": 1, "unit_price": 25.0},
                {"item_code": "2004", "item_name": "肝功能检查", "quantity": 1, "unit_price": 80.0}
            ]
            ```
            """)

    with tab3:
        st.subheader("📜 历史记录")

        if st.session_state.history:
            # 显示历史记录
            for i, record in enumerate(reversed(st.session_state.history)):
                with st.expander(f"{record['timestamp']} - {record['patient_id']} ({record['drg_code']})"):
                    st.json(record["result"])
        else:
            st.info("暂无历史记录")


if __name__ == "__main__":
    main()
