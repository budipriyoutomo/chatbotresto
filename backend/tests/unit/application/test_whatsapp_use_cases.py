"""E6-S1: register / pair / status / list / delete WhatsApp instance — RBAC, scope 404, 1:1."""

import uuid

import pytest

from app.application.context import RequestContext
from app.application.use_cases.whatsapp.instances import (
    DeleteWhatsappInstance,
    GetWhatsappInstanceStatus,
    ListWhatsappInstances,
    NewWhatsappInstance,
    PairWhatsappInstance,
    RegisterWhatsappInstance,
)
from app.domain.entities.outlet import Outlet
from app.domain.entities.whatsapp_instance import WhatsappInstance
from app.domain.errors import (
    DomainValidationError,
    EntityNotFound,
    PermissionDenied,
    ResourceConflict,
    WhatsappGatewayUnavailable,
)
from app.domain.value_objects.role import Role
from app.domain.value_objects.whatsapp_status import WhatsappStatus
from tests.fakes import (
    FakeClock,
    FakeOutletRepository,
    FakeSecretGenerator,
    FakeWhatsappGateway,
    FakeWhatsappInstanceRepository,
)

TENANT_A = uuid.uuid4()
TENANT_B = uuid.uuid4()
BRAND_A = uuid.uuid4()
OUTLET_A = uuid.uuid4()
OUTLET_B = uuid.uuid4()

SA = RequestContext(user_id=uuid.uuid4(), role=Role.SUPER_ADMIN, tenant_id=None)
TA = RequestContext(user_id=uuid.uuid4(), role=Role.TENANT_ADMIN, tenant_id=TENANT_A)
TA_B = RequestContext(user_id=uuid.uuid4(), role=Role.TENANT_ADMIN, tenant_id=TENANT_B)
OM = RequestContext(
    user_id=uuid.uuid4(),
    role=Role.OUTLET_MANAGER,
    tenant_id=TENANT_A,
    outlet_ids=frozenset({OUTLET_A}),
)
# Same role, same tenant, no assignment — the difference E2-S5 introduced.
OM_UNASSIGNED = RequestContext(user_id=uuid.uuid4(), role=Role.OUTLET_MANAGER, tenant_id=TENANT_A)

WEBHOOK_URL = "https://api.example.test/api/v1/webhooks/wuzapi"


def outlet_a() -> Outlet:
    return Outlet(
        id=OUTLET_A, tenant_id=TENANT_A, brand_id=BRAND_A, name="Sudirman", slug="sudirman"
    )


def outlet_b() -> Outlet:
    return Outlet(id=OUTLET_B, tenant_id=TENANT_B, brand_id=uuid.uuid4(), name="Lain", slug="lain")


def instance_a(**kw: object) -> WhatsappInstance:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "tenant_id": TENANT_A,
        "outlet_id": OUTLET_A,
        "phone_number": "6281234567890",
        "wuzapi_instance_id": "wz-1",
        "wuzapi_token": "tok-1",
        "webhook_secret": "whsec-1",
    }
    defaults.update(kw)
    return WhatsappInstance(**defaults)  # type: ignore[arg-type]


def register(
    instances: FakeWhatsappInstanceRepository,
    outlets: FakeOutletRepository,
    gateway: FakeWhatsappGateway,
) -> RegisterWhatsappInstance:
    return RegisterWhatsappInstance(
        instances, outlets, gateway, FakeSecretGenerator(), FakeClock(), WEBHOOK_URL
    )


class TestRegister:
    async def test_ta_registers_instance_for_own_outlet(self) -> None:
        instances = FakeWhatsappInstanceRepository()
        gateway = FakeWhatsappGateway()
        out = await register(instances, FakeOutletRepository([outlet_a()]), gateway).execute(
            TA, NewWhatsappInstance(outlet_id=OUTLET_A, phone_number="+62 812-3456-7890")
        )

        assert out.tenant_id == TENANT_A
        assert out.phone_number == "6281234567890"
        assert out.status is WhatsappStatus.DISCONNECTED
        assert out.wuzapi_instance_id == "wz-1"
        assert out.wuzapi_token == "tok-1"
        assert out.webhook_secret  # generated, never client-supplied
        assert gateway.created[0]["webhook_url"] == WEBHOOK_URL
        assert gateway.created[0]["webhook_secret"] == out.webhook_secret

    async def test_tenant_id_comes_from_outlet_not_from_caller_input(self) -> None:
        """SA has no tenant_id of their own — the instance inherits the outlet's tenant."""
        instances = FakeWhatsappInstanceRepository()
        out = await register(
            instances, FakeOutletRepository([outlet_a()]), FakeWhatsappGateway()
        ).execute(SA, NewWhatsappInstance(outlet_id=OUTLET_A, phone_number="6281234567890"))
        assert out.tenant_id == TENANT_A

    async def test_outlet_of_another_tenant_is_not_found(self) -> None:
        with pytest.raises(EntityNotFound):
            await register(
                FakeWhatsappInstanceRepository(),
                FakeOutletRepository([outlet_b()]),
                FakeWhatsappGateway(),
            ).execute(TA, NewWhatsappInstance(outlet_id=OUTLET_B, phone_number="6281234567890"))

    async def test_outlet_manager_cannot_register(self) -> None:
        with pytest.raises(PermissionDenied):
            await register(
                FakeWhatsappInstanceRepository(),
                FakeOutletRepository([outlet_a()]),
                FakeWhatsappGateway(),
            ).execute(OM, NewWhatsappInstance(outlet_id=OUTLET_A, phone_number="6281234567890"))

    async def test_second_instance_for_same_outlet_conflicts(self) -> None:
        instances = FakeWhatsappInstanceRepository([instance_a()])
        with pytest.raises(ResourceConflict):
            await register(
                instances, FakeOutletRepository([outlet_a()]), FakeWhatsappGateway()
            ).execute(TA, NewWhatsappInstance(outlet_id=OUTLET_A, phone_number="6289999999999"))

    async def test_phone_number_already_used_conflicts(self) -> None:
        instances = FakeWhatsappInstanceRepository([instance_a(outlet_id=uuid.uuid4())])
        with pytest.raises(ResourceConflict):
            await register(
                instances, FakeOutletRepository([outlet_a()]), FakeWhatsappGateway()
            ).execute(TA, NewWhatsappInstance(outlet_id=OUTLET_A, phone_number="6281234567890"))

    async def test_invalid_phone_number_is_validation_error(self) -> None:
        with pytest.raises(DomainValidationError):
            await register(
                FakeWhatsappInstanceRepository(),
                FakeOutletRepository([outlet_a()]),
                FakeWhatsappGateway(),
            ).execute(TA, NewWhatsappInstance(outlet_id=OUTLET_A, phone_number="0812"))

    async def test_gateway_failure_leaves_nothing_persisted(self) -> None:
        instances = FakeWhatsappInstanceRepository()
        with pytest.raises(WhatsappGatewayUnavailable):
            await register(
                instances,
                FakeOutletRepository([outlet_a()]),
                FakeWhatsappGateway(fail=True),
            ).execute(TA, NewWhatsappInstance(outlet_id=OUTLET_A, phone_number="6281234567890"))
        assert await instances.get_by_outlet(OUTLET_A) is None


class TestPair:
    async def test_pairing_returns_qr_and_moves_status_to_pairing(self) -> None:
        inst = instance_a()
        instances = FakeWhatsappInstanceRepository([inst])
        gateway = FakeWhatsappGateway()

        qr = await PairWhatsappInstance(instances, gateway, FakeClock()).execute(TA, inst.id)

        assert qr.qr_base64 == "QR=="
        assert gateway.qr_requests == ["wz-1"]
        stored = await instances.get(TENANT_A, inst.id)
        assert stored is not None and stored.status is WhatsappStatus.PAIRING

    async def test_other_tenant_gets_not_found(self) -> None:
        inst = instance_a()
        instances = FakeWhatsappInstanceRepository([inst])
        with pytest.raises(EntityNotFound):
            await PairWhatsappInstance(instances, FakeWhatsappGateway(), FakeClock()).execute(
                TA_B, inst.id
            )

    async def test_outlet_manager_cannot_pair(self) -> None:
        inst = instance_a()
        with pytest.raises(PermissionDenied):
            await PairWhatsappInstance(
                FakeWhatsappInstanceRepository([inst]), FakeWhatsappGateway(), FakeClock()
            ).execute(OM, inst.id)


class TestStatus:
    async def test_connected_status_is_persisted_with_timestamp(self) -> None:
        inst = instance_a()
        instances = FakeWhatsappInstanceRepository([inst])
        clock = FakeClock()

        out = await GetWhatsappInstanceStatus(
            instances, FakeWhatsappGateway(status="connected"), clock
        ).execute(TA, inst.id)

        assert out.status is WhatsappStatus.CONNECTED
        assert out.last_connected_at == clock.now()
        stored = await instances.get(TENANT_A, inst.id)
        assert stored is not None and stored.status is WhatsappStatus.CONNECTED

    async def test_gateway_down_falls_back_to_last_known_status(self) -> None:
        inst = instance_a(status=WhatsappStatus.CONNECTED)
        out = await GetWhatsappInstanceStatus(
            FakeWhatsappInstanceRepository([inst]), FakeWhatsappGateway(fail=True), FakeClock()
        ).execute(TA, inst.id)
        assert out.status is WhatsappStatus.CONNECTED

    async def test_outlet_manager_may_read_the_status_of_their_own_outlet(self) -> None:
        inst = instance_a()
        out = await GetWhatsappInstanceStatus(
            FakeWhatsappInstanceRepository([inst]), FakeWhatsappGateway(), FakeClock()
        ).execute(OM, inst.id)
        assert out.status is WhatsappStatus.DISCONNECTED

    async def test_an_unassigned_outlet_manager_gets_404_not_403(self) -> None:
        """15 §2 "R*": the phone→tenant mapping must not even be confirmable (AGENTS §7 #3)."""
        inst = instance_a()

        with pytest.raises(EntityNotFound):
            await GetWhatsappInstanceStatus(
                FakeWhatsappInstanceRepository([inst]), FakeWhatsappGateway(), FakeClock()
            ).execute(OM_UNASSIGNED, inst.id)


class TestList:
    async def test_sa_must_supply_tenant_id(self) -> None:
        with pytest.raises(DomainValidationError):
            await ListWhatsappInstances(FakeWhatsappInstanceRepository()).execute(
                SA, None, None, 1, 20
            )

    async def test_list_is_scoped_to_caller_tenant(self) -> None:
        instances = FakeWhatsappInstanceRepository(
            [
                instance_a(),
                instance_a(tenant_id=TENANT_B, outlet_id=OUTLET_B, phone_number="628999"),
            ]
        )
        rows, total = await ListWhatsappInstances(instances).execute(TA, None, None, 1, 20)
        assert total == 1
        assert rows[0].tenant_id == TENANT_A

    async def test_outlet_filter_applies(self) -> None:
        instances = FakeWhatsappInstanceRepository([instance_a()])
        rows, total = await ListWhatsappInstances(instances).execute(TA, None, uuid.uuid4(), 1, 20)
        assert (rows, total) == ([], 0)


class TestDelete:
    async def test_delete_removes_row_and_logs_out_gateway(self) -> None:
        inst = instance_a()
        instances = FakeWhatsappInstanceRepository([inst])
        gateway = FakeWhatsappGateway()

        await DeleteWhatsappInstance(instances, gateway).execute(TA, inst.id)

        assert gateway.deleted == ["wz-1"]
        assert await instances.get(TENANT_A, inst.id) is None

    async def test_gateway_failure_still_removes_the_row(self) -> None:
        """A dead WUZAPI must not strand the instance row (03 §4.4 fallback spirit)."""
        inst = instance_a()
        instances = FakeWhatsappInstanceRepository([inst])
        await DeleteWhatsappInstance(instances, FakeWhatsappGateway(fail=True)).execute(TA, inst.id)
        assert await instances.get(TENANT_A, inst.id) is None

    async def test_outlet_manager_cannot_delete(self) -> None:
        inst = instance_a()
        with pytest.raises(PermissionDenied):
            await DeleteWhatsappInstance(
                FakeWhatsappInstanceRepository([inst]), FakeWhatsappGateway()
            ).execute(OM, inst.id)
