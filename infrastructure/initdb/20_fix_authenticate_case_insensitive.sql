-- ==============================================================================
-- MIGRACIÓN 20: AUTENTICACIÓN INSENSIBLE A MAYÚSCULAS/MINÚSCULAS EN USERNAME Y EMAIL
-- ==============================================================================
CREATE OR REPLACE FUNCTION authenticate(
    email text,
    password text
) RETURNS jwt_token AS $$
DECLARE
    account usuarios;
    token_str text;
BEGIN
    SELECT a.* INTO account
    FROM usuarios AS a
    WHERE LOWER(trim(a.email)) = LOWER(trim(authenticate.email))
       OR LOWER(trim(a.username)) = LOWER(trim(authenticate.email))
    LIMIT 1;

    IF account IS NULL THEN
        RETURN NULL;
    END IF;

    IF account.password_hash = crypt(password, account.password_hash)
    THEN
        token_str := format(
            '{"role": "%s", "email": "%s", "uid": "%s", "sucursal_id": "%s"}',
            account.rol,
            account.email,
            account.id,
            COALESCE(account.sucursal_id::text, '')
        );
        RETURN row(token_str)::jwt_token;
    ELSE
        RETURN NULL;
    END IF;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

GRANT EXECUTE ON FUNCTION authenticate(text, text) TO anon;
