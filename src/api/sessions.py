"""
会话管理模块
管理多轮对话的会话状态
"""

import uuid
from typing import Optional
from collections import defaultdict


class ConversationMessage:
    """对话消息"""

    def __init__(self, role: str, content: str):
        self.role = role
        self.content = content

    def to_dict(self) -> dict:
        return {"role": self.role, "content": self.content}


class ConversationSession:
    """单轮对话会话"""

    def __init__(self, session_id: str):
        self.session_id = session_id
        self.messages: list[ConversationMessage] = []
        self.case_count = 0  # 该会话中分析的病例数

    def add_case(
        self,
        patient_id: str,
        drg_code: str,
        drg_name: str,
        drg_income: float,
        item_income: float,
        difference: float,
        diff_pct: float,
        recommended: str,
        reason: str,
        explanation: str
    ):
        """添加一次病例分析到对话历史"""
        self.case_count += 1

        # 添加用户消息（病例数据）
        case_info = f"""【病例 {self.case_count}】

患者ID：{patient_id}
DRG代码：{drg_code}（{drg_name}）

结算对比：
- DRG结算收入：¥{drg_income:,.2f}
- 项目付费收入：¥{item_income:,.2f}
- 差值：¥{difference:,.2f}（{diff_pct:+.1f}%）
- 推荐策略：{recommended}
- 推荐理由：{reason}"""

        self.messages.append(ConversationMessage("user", case_info))

        # 添加助手消息（LLM解释）
        self.messages.append(ConversationMessage("assistant", explanation))

    def get_messages(self) -> list[dict]:
        """获取消息列表（用于API调用）"""
        return [msg.to_dict() for msg in self.messages]

    def get_turn_count(self) -> int:
        """获取对话轮次"""
        return self.case_count


class SessionStore:
    """
    会话存储管理器

    使用内存字典存储会话，支持：
    - 创建新会话
    - 获取已有会话
    - 自动清理过期会话（可选）
    """

    def __init__(self, max_sessions: int = 1000):
        self._sessions: dict[str, ConversationSession] = {}
        self.max_sessions = max_sessions

    def create_session(self) -> str:
        """创建新会话，返回 session_id"""
        session_id = str(uuid.uuid4())
        self._sessions[session_id] = ConversationSession(session_id)
        return session_id

    def get_session(self, session_id: str) -> Optional[ConversationSession]:
        """获取会话，不存在则返回 None"""
        return self._sessions.get(session_id)

    def has_session(self, session_id: str) -> bool:
        """检查会话是否存在"""
        return session_id in self._sessions

    def delete_session(self, session_id: str) -> bool:
        """删除会话"""
        if session_id in self._sessions:
            del self._sessions[session_id]
            return True
        return False

    def get_or_create_session(self, session_id: Optional[str]) -> tuple[ConversationSession, bool]:
        """
        获取或创建会话

        Returns:
            (session, is_new): 会话对象和是否新建的标识
        """
        if session_id and session_id in self._sessions:
            return self._sessions[session_id], False

        new_session_id = session_id or self.create_session()
        if session_id:
            self._sessions[session_id] = ConversationSession(session_id)
        return self._sessions[session_id or new_session_id], session_id is None

    def list_sessions(self) -> list[str]:
        """列出所有会话ID"""
        return list(self._sessions.keys())

    def clear_all(self):
        """清空所有会话（用于测试或重置）"""
        self._sessions.clear()


# 全局会话存储实例
_session_store: Optional[SessionStore] = None


def get_session_store() -> SessionStore:
    """获取全局会话存储实例"""
    global _session_store
    if _session_store is None:
        _session_store = SessionStore()
    return _session_store


def reset_session_store():
    """重置会话存储（用于测试）"""
    global _session_store
    if _session_store:
        _session_store.clear_all()
    _session_store = SessionStore()
