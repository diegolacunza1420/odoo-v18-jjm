-- disable bank synchronisation links
UPDATE account_online_link
   SET provider_data = '',
       client_id = 'duplicate';
-- disable contacting odfoofin production database
UPDATE ir_config_parameter
    SET value = 'sandbox'
    WHERE key = 'account_online_synchronization.proxy_mode';
