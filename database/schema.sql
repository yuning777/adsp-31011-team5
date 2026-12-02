drop table if exists hvfhv_trip, yellow_trip, trip,
    rate_code, payment_type, service_provider, taxi_zone cascade;

create table taxi_zone (
    location_id   int primary key,
    borough       varchar(50),
    zone_name     varchar(100),
    service_zone  varchar(50)
);

create table service_provider (
    provider_id    int primary key,
    provider_name  varchar(50) not null,
    service_type   varchar(10) not null check (service_type in ('yellow', 'hvfhv'))
);

create table payment_type (
    payment_type_id  int primary key,
    payment_name     varchar(30) not null
);

create table rate_code (
    rate_code_id  int primary key,
    rate_name     varchar(50) not null
);

create table trip (
    trip_id               bigint generated always as identity primary key,
    provider_id           int not null references service_provider(provider_id),
    pickup_zone_id        int not null references taxi_zone(location_id),
    dropoff_zone_id       int not null references taxi_zone(location_id),
    pickup_at             timestamp not null,
    dropoff_at            timestamp not null,
    trip_distance         numeric(8,2),
    fare_amount           numeric(10,2),
    tip_amount            numeric(10,2),
    tolls_amount          numeric(10,2),
    congestion_surcharge  numeric(10,2),
    airport_fee           numeric(10,2),
    cbd_congestion_fee    numeric(10,2),
    source_file           varchar(100) not null,
    check (dropoff_at >= pickup_at)
);

create table yellow_trip (
    trip_id          bigint primary key references trip(trip_id) on delete cascade,
    payment_type_id  int references payment_type(payment_type_id),
    rate_code_id     int references rate_code(rate_code_id),
    passenger_count  int,
    total_amount     numeric(10,2)
);

create table hvfhv_trip (
    trip_id              bigint primary key references trip(trip_id) on delete cascade,
    request_at           timestamp,
    on_scene_at          timestamp,
    driver_pay           numeric(10,2),
    shared_request_flag  char(1),
    wav_request_flag     char(1)
);

create index idx_trip_pickup_at on trip(pickup_at);
create index idx_trip_pickup_zone on trip(pickup_zone_id);
create index idx_trip_provider on trip(provider_id);