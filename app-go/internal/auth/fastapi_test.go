package auth_test

import (
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/cayetano-c/chat-empresarial/app-go/internal/auth"
)

const (
	testToken      = "token-de-prueba"
	testServiceKey = "clave-de-servicio-de-prueba"
)

func newFakeFastAPI(t *testing.T) *httptest.Server {
	t.Helper()
	mux := http.NewServeMux()
	mux.HandleFunc("/auth/validar", func(w http.ResponseWriter, r *http.Request) {
		switch r.Header.Get("Authorization") {
		case "Bearer " + testToken:
			_, _ = w.Write([]byte(`{"username":"ana"}`))
		case "Bearer roto":
			w.WriteHeader(http.StatusInternalServerError)
		default:
			w.WriteHeader(http.StatusUnauthorized)
		}
	})
	mux.HandleFunc("/auth/usuarios/", func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("X-Service-Key") != testServiceKey {
			w.WriteHeader(http.StatusForbidden)
			return
		}
		name := strings.TrimPrefix(r.URL.Path, "/auth/usuarios/")
		_, _ = fmt.Fprintf(w, `{"exists": %t}`, name == "ana")
	})
	srv := httptest.NewServer(mux)
	t.Cleanup(srv.Close)
	return srv
}

func TestFastAPIValidate(t *testing.T) {
	srv := newFakeFastAPI(t)
	a, err := auth.NewFastAPIAuth(srv.URL, testServiceKey)
	if err != nil {
		t.Fatal(err)
	}

	if user, err := a.Validate(testToken); err != nil || user != "ana" {
		t.Fatalf("token válido: %q, %v", user, err)
	}
	if _, err := a.Validate("otro"); !errors.Is(err, auth.ErrInvalidToken) {
		t.Fatalf("token inválido: error = %v", err)
	}
	if _, err := a.Validate(""); !errors.Is(err, auth.ErrInvalidToken) {
		t.Fatalf("token vacío: error = %v", err)
	}
	// Un error 500 del servicio no es culpa del token: es "no disponible".
	if _, err := a.Validate("roto"); !errors.Is(err, auth.ErrUnavailable) {
		t.Fatalf("respuesta 500: error = %v", err)
	}
}

func TestFastAPIValidateServiceDown(t *testing.T) {
	srv := newFakeFastAPI(t)
	a, _ := auth.NewFastAPIAuth(srv.URL, testServiceKey)
	srv.Close() // se apaga el servicio

	_, err := a.Validate(testToken)
	if !errors.Is(err, auth.ErrUnavailable) {
		t.Fatalf("servicio apagado: error = %v, esperado ErrUnavailable", err)
	}
	if errors.Is(err, auth.ErrInvalidToken) {
		t.Fatal("un servicio apagado no debe confundirse con un token inválido")
	}
}

func TestFastAPIUserExists(t *testing.T) {
	srv := newFakeFastAPI(t)
	a, _ := auth.NewFastAPIAuth(srv.URL, testServiceKey)

	if !a.UserExists("ana") || !a.UserExists(" ANA ") {
		t.Fatal("ana debería existir")
	}
	if a.UserExists("pepe") {
		t.Fatal("pepe no debería existir")
	}

	wrongKey, _ := auth.NewFastAPIAuth(srv.URL, "otra-clave")
	if wrongKey.UserExists("ana") {
		t.Fatal("con una clave de servicio incorrecta debe devolver false")
	}
}

func TestNewFastAPIAuthValidation(t *testing.T) {
	if _, err := auth.NewFastAPIAuth("", testServiceKey); err == nil {
		t.Error("se esperaba error sin dirección")
	}
	if _, err := auth.NewFastAPIAuth("http://127.0.0.1:8000", ""); err == nil {
		t.Error("se esperaba error sin clave de servicio")
	}
}
