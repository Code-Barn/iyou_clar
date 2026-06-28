from mozilla_django_oidc.auth import OIDCAuthenticationBackend


class MyOIDCAuthenticationBackend(OIDCAuthenticationBackend):
    def get_username(self, claims):
        return claims["sub"]

    def create_user(self, claims):
        user = super().create_user(claims)
        user.set_unusable_password()
        user.first_name = claims.get("given_name", "")
        user.last_name = claims.get("family_name", "")
        user.email = claims.get("email", "")
        user.save(update_fields=["first_name", "last_name", "email"])
        return user

    def update_user(self, claims, user):
        user.first_name = claims.get("given_name", "")
        user.last_name = claims.get("family_name", "")
        user.email = claims.get("email", "")
        user.save(update_fields=["first_name", "last_name", "email"])
        return user
