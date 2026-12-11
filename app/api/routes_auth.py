from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.schemas.auth import LegacyClaimRequest, LoginRequest, RegisterRequest
from app.services.auth_service import AuthError, AuthService, Principal
from app.services.document_service import DocumentService


router = APIRouter(prefix="/auth", tags=["authentication"])
bearer_scheme = HTTPBearer(auto_error=False)


def get_current_principal(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> Principal:
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail={"code": "AUTHENTICATION_REQUIRED", "message": "Please log in to continue."},
            headers={"WWW-Authenticate": "Bearer"},
        )
    auth_service: AuthService = request.app.state.auth_service
    principal = auth_service.get_principal(credentials.credentials)
    if principal is None:
        raise HTTPException(
            status_code=401,
            detail={"code": "SESSION_INVALID", "message": "Your session has expired. Please log in again."},
            headers={"WWW-Authenticate": "Bearer"},
        )
    return principal


def require_user(
    principal: Principal = Depends(get_current_principal),
) -> Principal:
    if principal.kind != "user":
        raise HTTPException(
            status_code=403,
            detail={"code": "USER_ACCOUNT_REQUIRED", "message": "This action requires a user account."},
        )
    return principal


def _raise_auth_error(error: AuthError) -> None:
    raise HTTPException(
        status_code=error.status_code,
        detail={"code": error.code, "message": error.message},
    ) from error


def configure(document_service: DocumentService) -> APIRouter:
    @router.post("/register", status_code=status.HTTP_201_CREATED)
    def register(request: RegisterRequest, http_request: Request):
        try:
            auth_service: AuthService = http_request.app.state.auth_service
            return auth_service.register(
                request.full_name, str(request.email), request.password
            )
        except AuthError as exc:
            _raise_auth_error(exc)

    @router.post("/login")
    def login(request: LoginRequest, http_request: Request):
        try:
            auth_service: AuthService = http_request.app.state.auth_service
            return auth_service.login(str(request.email), request.password)
        except AuthError as exc:
            _raise_auth_error(exc)

    @router.post("/demo")
    async def create_demo_session(http_request: Request):
        auth_service: AuthService = http_request.app.state.auth_service
        result = auth_service.create_demo_session()
        try:
            await document_service.ensure_demo_documents(result["user"]["id"])
        except Exception:
            auth_service.logout(result["token"])
            raise
        return result

    @router.get("/me")
    def current_user(
        http_request: Request,
        principal: Principal = Depends(get_current_principal),
    ):
        auth_service: AuthService = http_request.app.state.auth_service
        if principal.kind == "demo":
            return {
                "user": {
                    "id": principal.id,
                    "full_name": principal.full_name,
                    "email": None,
                },
                "kind": principal.kind,
                "legacy_claim": {"eligible": False, "claimed": False},
            }
        return {
            "user": {
                "id": principal.id,
                "full_name": principal.full_name,
                "email": principal.email,
            },
            "kind": principal.kind,
            "legacy_claim": auth_service.legacy_claim_status(principal),
        }

    @router.post("/logout", dependencies=[Depends(get_current_principal)])
    def logout(
        http_request: Request,
        credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    ):
        auth_service: AuthService = http_request.app.state.auth_service
        auth_service.logout(credentials.credentials)
        return {"message": "You have been logged out."}

    @router.post("/legacy-documents/request-code")
    def request_legacy_code(
        http_request: Request,
        principal: Principal = Depends(require_user),
    ):
        try:
            auth_service: AuthService = http_request.app.state.auth_service
            auth_service.request_legacy_claim(principal)
        except AuthError as exc:
            _raise_auth_error(exc)
        return {"message": "A verification code has been sent to your email address."}

    @router.post("/legacy-documents/claim")
    def claim_legacy_documents(
        request: LegacyClaimRequest,
        http_request: Request,
        principal: Principal = Depends(require_user),
    ):
        try:
            auth_service: AuthService = http_request.app.state.auth_service
            count = auth_service.confirm_legacy_claim(principal, request.code)
        except AuthError as exc:
            _raise_auth_error(exc)
        return {
            "message": "Your existing documents are now available in your workspace.",
            "documents_claimed": count,
        }

    return router
