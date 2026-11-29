from app.security import decode_access_token

USER = {
    "email": "Prueba@Mail.com",
    "password": "hola1234",
    "full_name": "Usuario Prueba",
    "phone": "600000000",
}


def test_login_rejects_wrong_password(client):
    client.post("/auth/register", json=USER)

    response = client.post(
        "/auth/login",
        json={"email": USER["email"], "password": USER["password"]},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert decode_access_token(body["access_token"])["sub"] == "1"
    
    
def test_login_returns_invalid_password(client):
    client.post("/auth/register", json=USER)
    
    response = client.post(
        "/auth/login",
        json={"email": USER["email"], "password":"other-password"}
    )
    
    assert response.status_code == 401
    assert response.json() == {"detail": "incorrect email or password"}

    
def test_login_rejects_unknown_email(client):
    response = client.post(
        "auth/login",
        json={"email": "nadie@gmail.com", "password": "hola1234"}
    )    
    
    assert response.status_code == 401
    assert response.json() == {"detail": "incorrect email or password"}
    
