begin;
create schema if not exists irrigation;
revoke all on schema irrigation from public;

create table if not exists irrigation.devices (
    id text primary key,
    config jsonb not null,
    revision bigint not null default 1,
    status jsonb,
    last_start bigint
);
create table if not exists irrigation.readings (
    device text references irrigation.devices,
    ts bigint not null,
    data jsonb not null,
    primary key(device, ts)
);
create table if not exists irrigation.commands (
    id uuid primary key,
    device text not null references irrigation.devices,
    operator_id uuid not null,
    payload jsonb not null,
    created bigint not null,
    result jsonb
);
create index if not exists commands_by_device on irrigation.commands(device, created desc);
alter table irrigation.devices enable row level security;
alter table irrigation.readings enable row level security;
alter table irrigation.commands enable row level security;
commit;
