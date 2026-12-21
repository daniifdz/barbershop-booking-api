from tests.helpers import PASSWORD, setup_client_context

EMAIL = "cliente@example.com" 
NEW_PASSWORD = "a-different-passphrase-42"



def change_password(client, headers, current=PASSWORD, new=NEW_PASSWORD, **kwargs):
    return client.post(
        "/auth/me/password",
        json={"current_password": current, "new_password": new},
        headers=headers,
        **kwargs,
    )
    
def login(client, password):
    return client.post("/auth/login", json={"email": EMAIL, "password": password})    


def test_client_changes_their_password(client, db_session):
    _, _, _, headers = setup_client_context(client, db_session)
    
    response = change_password(client, headers)

    assert response.status_code == 204
    assert response.content == b""
    assert login(client, NEW_PASSWORD).status_code == 200
    assert login(client, PASSWORD).status_code == 401