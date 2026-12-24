
"""PostgreSQL concurrency tests for telemetry and synchronization sessions."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.core.enums import DeviceStatus, SyncSessionStatus
from app.core.exceptions import ConflictError
from app.models.device import Device
from app.models.sync_session import SynchronizationSession
from app.models.telemetry_message import TelemetryMessage
from app.schemas.sync import SyncSessionCompleteRequest
from app.schemas.telemetry import TelemetryCreate
from app.services.sync_service import SyncService
from app.services.telemetry_service import TelemetryService


def create_device_and_session(
    session_factory: sessionmaker,
) -> tuple[UUID, UUID, str]:
    """Create a device and an active synchronization session."""

    device_uid = f"ESP32-CONCURRENCY-{uuid4().hex[:12]}"

    with session_factory() as db:
        device = Device(
            device_uid=device_uid,
            name="Concurrency Test Device",
            device_type="esp32",
            status=DeviceStatus.ACTIVE.value,
            is_deleted=False,
        )

        db.add(device)
        db.flush()

        sync_session = SynchronizationSession(
            device_id=device.id,
            client_identifier="android-concurrency-test",
            status=SyncSessionStatus.IN_PROGRESS.value,
        )

        db.add(sync_session)
        db.commit()

        return device.id, sync_session.id, device_uid


def make_payload(
    session_id: UUID,
    message_uid: str,
    device_uid: str,
) -> TelemetryCreate:
    """Create a valid telemetry payload."""

    return TelemetryCreate(
        message_uid=message_uid,
        device_uid=device_uid,
        sync_session_id=session_id,
        temperature=23.5,
        light_level=450.0,
        priority="normal",
        source="android_sync",
        collected_at=datetime.now(timezone.utc),
    )


def get_session_state(
    session_factory: sessionmaker,
    session_id: UUID,
) -> SynchronizationSession:
    """Read the session using a fresh database connection."""

    with session_factory() as db:
        return db.execute(
            select(SynchronizationSession).where(
                SynchronizationSession.id == session_id
            )
        ).scalar_one()


def count_session_messages(
    session_factory: sessionmaker,
    session_id: UUID,
) -> int:
    """Count persisted messages belonging to the session."""

    with session_factory() as db:
        return db.scalar(
            select(func.count())
            .select_from(TelemetryMessage)
            .where(
                TelemetryMessage.sync_session_id == session_id
            )
        ) or 0


def test_parallel_ingestion_updates_counters_atomically(
    postgres_session_factory,
):
    """Parallel unique messages must not lose counter updates."""

    session_factory = postgres_session_factory

    _, session_id, device_uid = create_device_and_session(
        session_factory
    )

    message_count = 8
    barrier = Barrier(message_count)

    def ingest(index: int) -> bool:
        with session_factory() as db:
            payload = make_payload(
                session_id,
                f"parallel-{device_uid}-{index}",
                device_uid,
            )

            barrier.wait(timeout=15)

            _, is_duplicate = TelemetryService.ingest_single(
                db,
                payload,
                commit=True,
            )

            return is_duplicate

    with ThreadPoolExecutor(max_workers=message_count) as executor:
        results = list(executor.map(ingest, range(message_count)))

    assert results == [False] * message_count

    session_obj = get_session_state(
        session_factory,
        session_id,
    )

    assert session_obj.messages_received == message_count
    assert session_obj.messages_synchronized == message_count
    assert session_obj.messages_duplicated == 0

    assert (
        count_session_messages(session_factory, session_id)
        == message_count
    )


def test_parallel_duplicate_uid_creates_only_one_message(
    postgres_session_factory,
):
    """Concurrent submissions of the same UID must be idempotent."""

    session_factory = postgres_session_factory

    _, session_id, device_uid = create_device_and_session(
        session_factory
    )

    barrier = Barrier(2)

    message_uid = f"duplicate-{device_uid}"

    def ingest() -> bool:
        with session_factory() as db:
            payload = make_payload(
                session_id,
                message_uid,
                device_uid,
            )

            barrier.wait(timeout=15)

            _, is_duplicate = TelemetryService.ingest_single(
                db,
                payload,
                commit=True,
            )

            return is_duplicate

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(lambda _: ingest(), range(2))
        )

    assert sorted(results) == [False, True]

    session_obj = get_session_state(
        session_factory,
        session_id,
    )

    assert session_obj.messages_received == 2
    assert session_obj.messages_synchronized == 1
    assert session_obj.messages_duplicated == 1

    assert count_session_messages(session_factory, session_id) == 1


def test_ingestion_racing_with_session_completion(
    postgres_session_factory,
):
    """Ingestion and completion must produce consistent final state."""

    session_factory = postgres_session_factory

    _, session_id, device_uid = create_device_and_session(
        session_factory
    )

    barrier = Barrier(2)

    def ingest() -> str:
        with session_factory() as db:
            payload = make_payload(
                session_id,
                f"completion-{device_uid}",
                device_uid,
            )

            barrier.wait(timeout=15)

            try:
                TelemetryService.ingest_single(
                    db,
                    payload,
                    commit=True,
                )

                return "accepted"

            except ConflictError:
                db.rollback()
                return "rejected"

    def complete() -> str:
        with session_factory() as db:
            payload = SyncSessionCompleteRequest(
                status=SyncSessionStatus.COMPLETED,
            )

            barrier.wait(timeout=15)

            SyncService.complete_session(
                db,
                session_id,
                payload,
            )

            return "completed"

    with ThreadPoolExecutor(max_workers=2) as executor:
        ingestion_future = executor.submit(ingest)
        completion_future = executor.submit(complete)

        ingestion_result = ingestion_future.result(timeout=30)
        completion_result = completion_future.result(timeout=30)

    assert ingestion_result in {"accepted", "rejected"}
    assert completion_result == "completed"

    session_obj = get_session_state(
        session_factory,
        session_id,
    )

    persisted_messages = count_session_messages(
        session_factory,
        session_id,
    )

    assert session_obj.status == SyncSessionStatus.COMPLETED.value

    assert session_obj.messages_received == persisted_messages
    assert session_obj.messages_synchronized == persisted_messages
    assert session_obj.messages_duplicated == 0

    if ingestion_result == "accepted":
        assert persisted_messages == 1
    else:
        assert persisted_messages == 0


def test_parallel_duplicates_and_acknowledgements_do_not_conflict(
    postgres_session_factory,
):
    """Ten simultaneous copies create one record, ten simultaneous ACKs one acknowledgement."""

    session_factory = postgres_session_factory

    _, session_id, device_uid = create_device_and_session(session_factory)

    workers = 10
    payload = make_payload(session_id, f"same-{device_uid}", device_uid)
    barrier = Barrier(workers)

    def ingest(_: int) -> tuple[UUID, bool]:
        with session_factory() as db:
            barrier.wait(timeout=15)
            message, is_duplicate = TelemetryService.ingest_single(db, payload)
            return message.id, is_duplicate

    def acknowledge(message_id: UUID) -> bool:
        with session_factory() as db:
            barrier.wait(timeout=15)
            return TelemetryService.acknowledge_message(db, message_id).already_acknowledged

    with ThreadPoolExecutor(max_workers=workers) as executor:
        stored = list(executor.map(ingest, range(workers)))
        message_id = stored[0][0]
        acknowledged = list(executor.map(acknowledge, [message_id] * workers))

    assert {item[0] for item in stored} == {message_id}
    assert [item[1] for item in stored].count(False) == 1
    assert acknowledged.count(False) == 1

    with session_factory() as db:
        attempts, total = TelemetryService.list_attempts(db, message_id)

    assert total == workers + 1
    assert sorted(a.attempt_number for a in attempts) == list(range(1, workers + 2))
