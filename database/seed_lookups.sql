insert into service_provider (provider_id, provider_name, service_type) values
    (1, 'Yellow Taxi', 'yellow'),
    (2, 'Uber', 'hvfhv'),
    (3, 'Lyft', 'hvfhv');

insert into payment_type (payment_type_id, payment_name) values
    (0, 'Flex Fare trip'),
    (1, 'Credit card'),
    (2, 'Cash'),
    (3, 'No charge'),
    (4, 'Dispute'),
    (5, 'Unknown'),
    (6, 'Voided trip');

insert into rate_code (rate_code_id, rate_name) values
    (1, 'Standard rate'),
    (2, 'JFK'),
    (3, 'Newark'),
    (4, 'Nassau or Westchester'),
    (5, 'Negotiated fare'),
    (6, 'Group ride'),
    (99, 'Null/unknown');