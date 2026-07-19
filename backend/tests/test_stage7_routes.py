"""阶段7路由冒烟测试。"""
import pytest
from unittest.mock import AsyncMock, patch
from core.security import hash_password, create_access_token


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _setup_admin_user(session_factory):
    from modules.auth.models import User, UserRole
    from sqlalchemy import select

    async with session_factory() as db:
        result = await db.execute(select(User).where(User.username == "admin"))
        user = result.scalar_one_or_none()
        if not user:
            user = User(
                username="admin",
                hashed_password=hash_password("admin123"),
                display_name="系统管理员",
                role=UserRole.ADMIN,
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)
        return create_access_token(user.id, user.username, user.role.value)


class TestStage7Routes:
    @pytest.mark.asyncio
    async def test_training_hint_and_report_routes(self, client, test_session_factory):
        token = await _setup_admin_user(test_session_factory)
        topo = await client.post("/api/v1/topologies", json={"name": "阶段7拓扑"}, headers=auth_header(token))
        assert topo.status_code == 200
        topo_id = topo.json()["id"]

        device = await client.post(
            "/api/v1/devices",
            json={
                "hostname": "Stage7R1",
                "mgmt_ip": "10.10.10.10",
                "device_type": "router",
                "topology_id": topo_id,
            },
            headers=auth_header(token),
        )
        assert device.status_code == 200

        lab = await client.post(
            "/api/v1/training/labs",
            json={"title": "阶段7训练", "topology_id": topo_id, "objectives": ["恢复接口"]},
            headers=auth_header(token),
        )
        assert lab.status_code == 200
        lab_id = lab.json()["id"]

        await client.put(f"/api/v1/training/labs/{lab_id}", json={"status": "ready"}, headers=auth_header(token))
        session = await client.post("/api/v1/training/sessions", json={"lab_id": lab_id}, headers=auth_header(token))
        assert session.status_code == 200
        session_id = session.json()["id"]

        fake_ai = AsyncMock()
        fake_ai.coach_training = AsyncMock(return_value={
            "summary": "summary",
            "next_steps": ["step-1"],
            "corrections": ["fix-1"],
            "explanations": ["explain-1"],
            "risk_notes": ["risk-1"],
            "coach_text": "coach",
        })
        fake_ai.generate_report = AsyncMock(return_value={
            "title": "report title",
            "summary": "report summary",
            "key_findings": ["finding"],
            "root_causes": ["cause"],
            "impact_analysis": ["impact"],
            "recommendations": ["recommendation"],
            "report_text": "report text",
        })
        fake_knowledge = AsyncMock()
        fake_knowledge.search = AsyncMock(return_value=[{"text": "snippet", "title": "doc-a"}])
        with patch("modules.training.router._get_ai_service", return_value=fake_ai), patch("modules.training.router._get_knowledge_service", return_value=fake_knowledge):
            hint = await client.get(f"/api/v1/training/sessions/{session_id}/hint", headers=auth_header(token))
            assert hint.status_code == 200
            hint_data = hint.json()
            assert hint_data["session_id"] == session_id
            assert hint_data["next_steps"]

            report = await client.get(f"/api/v1/training/sessions/{session_id}/report", headers=auth_header(token))
            assert report.status_code == 200
            report_data = report.json()
            assert report_data["session_id"] == session_id
            assert report_data["report_text"]

    @pytest.mark.asyncio
    async def test_knowledge_health_route(self, client, test_session_factory):
        token = await _setup_admin_user(test_session_factory)
        fake_knowledge = AsyncMock()
        fake_knowledge.health_check = AsyncMock(return_value={
            "available": True,
            "provider": "anythingllm",
            "workspace_slug": "ip-ops-kb",
        })
        with patch("modules.ai_text.router._get_knowledge_service", return_value=fake_knowledge):
            resp = await client.get("/api/v1/ai/knowledge/health", headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert "available" in data
        assert "provider" in data
