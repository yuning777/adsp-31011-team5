do $$
declare n int;
begin
    select count(*) into n
    from information_schema.tables
    where table_schema = 'public'
      and table_name in ('taxi_zone', 'service_provider', 'payment_type', 'rate_code',
                         'trip', 'yellow_trip', 'hvfhv_trip');
    if n <> 7 then raise exception 'expected 7 tables, found %', n; end if;

    select count(*) into n
    from information_schema.table_constraints
    where table_schema = 'public' and constraint_type = 'FOREIGN KEY';
    if n <> 7 then raise exception 'expected 7 foreign keys, found %', n; end if;

    select count(*) into n from service_provider;
    if n <> 3 then raise exception 'expected 3 providers, found %', n; end if;

    insert into taxi_zone values (1, 'EWR', 'Newark Airport', 'EWR');

    begin
        insert into trip (provider_id, pickup_location_id, dropoff_location_id,
                          pickup_at, dropoff_at, source_file)
        values (1, 9999, 1, now(), now(), 'test');
        raise exception 'foreign key on pickup_location_id was not enforced';
    exception when foreign_key_violation then null;
    end;

    begin
        insert into trip (provider_id, pickup_location_id, dropoff_location_id,
                          pickup_at, dropoff_at, source_file)
        values (1, 1, 1, now(), now() - interval '1 hour', 'test');
        raise exception 'dropoff before pickup was not rejected';
    exception when check_violation then null;
    end;

    raise notice 'schema checks passed';
end $$;
