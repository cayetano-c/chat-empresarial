package apiclient_test

import (
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"github.com/cayetano-c/chat-empresarial/app-go/internal/apiclient"
	"github.com/cayetano-c/chat-empresarial/app-go/internal/auth"
	"github.com/cayetano-c/chat-empresarial/app-go/internal/handlers"
	"github.com/cayetano-c/chat-empresarial/app-go/internal/models"
	"github.com/cayetano-c/chat-empresarial/app-go/internal/services"
	"github.com/cayetano-c/chat-empresarial/app-go/internal/storage"
)

// newServer levanta un servidor de prueba real (con handlers, servicio y almacén).
func newServer(t *testing.T) *httptest.Server {
	t.Helper()
	path := filepath.Join(t.TempDir(), "users.json")
	if err := os.WriteFile(path, []byte(`[{"username":"ana"},{"username":"luis"}]`), 0o644); err != nil {
		t.Fatal(err)
	}
	a, err := auth.NewMockAuth(path)
	if err != nil {
		t.Fatal(err)
	}
	st, err := storage.NewStore("")
	if err != nil {
		t.Fatal(err)
	}
	srv := httptest.NewServer(handlers.New(services.NewChatService(st, a), a).Routes())
	t.Cleanup(srv.Close)
	return srv
}

func TestChatBetweenTwoClients(t *testing.T) {
	srv := newServer(t)
	ana, luis := apiclient.New(srv.URL), apiclient.New(srv.URL)
	if err := ana.Login("ana", ""); err != nil {
		t.Fatal(err)
	}
	if err := luis.Login("Luis", ""); err != nil { // se normaliza a minúsculas
		t.Fatal(err)
	}

	msg, err := ana.Send("luis", "hola")
	if err != nil || msg.ID != 1 {
		t.Fatalf("Send = %+v, %v", msg, err)
	}

	got, err := luis.NewMessages()
	if err != nil || len(got) != 1 || got[0].Text != "hola" {
		t.Fatalf("NewMessages = %v, %v", got, err)
	}
	got, err = luis.NewMessages() // el mismo mensaje no debe llegar dos veces
	if err != nil || len(got) != 0 {
		t.Fatalf("segunda consulta debería estar vacía: %v, %v", got, err)
	}

	hist, err := luis.History("ana", 1)
	if err != nil || len(hist) != 1 {
		t.Fatalf("History = %v, %v", hist, err)
	}
}

func TestLoginErrors(t *testing.T) {
	srv := newServer(t)

	c := apiclient.New(srv.URL)
	err := c.Login("pepe", "")
	if err == nil || !strings.Contains(err.Error(), "no está registrado") {
		t.Fatalf("usuario inexistente: error = %v", err)
	}
	if err := c.Login("   ", ""); err == nil {
		t.Fatal("usuario vacío debería dar error")
	}
}

func TestSendErrors(t *testing.T) {
	srv := newServer(t)
	c := apiclient.New(srv.URL)
	if err := c.Login("ana", ""); err != nil {
		t.Fatal(err)
	}

	if _, err := c.Send("luis", "   "); !errors.Is(err, models.ErrEmptyMessage) {
		t.Errorf("mensaje vacío: error = %v", err)
	}
	_, err := c.Send("pepe", "hola")
	var apiErr *apiclient.APIError
	if !errors.As(err, &apiErr) || apiErr.Status != 404 {
		t.Errorf("destinatario inexistente: error = %v", err)
	}
}

func TestLogoutClearsSession(t *testing.T) {
	srv := newServer(t)
	c := apiclient.New(srv.URL)
	if err := c.Login("ana", ""); err != nil {
		t.Fatal(err)
	}
	c.Logout()
	if c.Username() != "" {
		t.Fatal("después de Logout no debe quedar usuario")
	}
	if _, err := c.NewMessages(); err == nil {
		t.Fatal("sin sesión, el servidor debe rechazar la consulta")
	}
}

func TestServerDown(t *testing.T) {
	srv := newServer(t)
	url := srv.URL
	srv.Close() // se apaga el servidor

	err := apiclient.New(url).Login("ana", "")
	if err == nil {
		t.Fatal("se esperaba error de conexión")
	}
	var apiErr *apiclient.APIError
	if errors.As(err, &apiErr) {
		t.Fatalf("debería ser un error de conexión, no una respuesta del servidor: %v", err)
	}
}

// newFakeAuth simula el servicio FastAPI: acepta a "ana" con la contraseña indicada
// y cuenta cuántas veces se llamó a /auth/logout.
func newFakeAuth(t *testing.T, password string) (*httptest.Server, *int32) {
	t.Helper()
	var logouts int32
	mux := http.NewServeMux()
	mux.HandleFunc("/auth/login", func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Username string `json:"username"`
			Password string `json:"password"`
		}
		_ = json.NewDecoder(r.Body).Decode(&body)
		w.Header().Set("Content-Type", "application/json")
		if body.Username == "ana" && body.Password == password {
			_, _ = w.Write([]byte(`{"access_token":"demo-ana","token_type":"bearer"}`))
			return
		}
		w.WriteHeader(http.StatusUnauthorized)
		_, _ = w.Write([]byte(`{"error":"Credenciales inválidas o cuenta bloqueada"}`))
	})
	mux.HandleFunc("/auth/logout", func(w http.ResponseWriter, r *http.Request) {
		atomic.AddInt32(&logouts, 1)
		_, _ = w.Write([]byte(`{"message":"Sesión cerrada"}`))
	})
	srv := httptest.NewServer(mux)
	t.Cleanup(srv.Close)
	return srv, &logouts
}

func TestLoginWithAuthService(t *testing.T) {
	chat := newServer(t)
	password := fmt.Sprintf("pw-%d", time.Now().UnixNano()) // contraseña inventada solo para la prueba
	fake, logouts := newFakeAuth(t, password)
	c := apiclient.NewWithAuth(chat.URL, fake.URL)

	// Credenciales inválidas: el servicio las rechaza y no queda sesión.
	err := c.Login("ana", "otra-cosa")
	var apiErr *apiclient.APIError
	if !errors.As(err, &apiErr) || apiErr.Status != 401 {
		t.Fatalf("contraseña incorrecta: error = %v", err)
	}
	if c.Username() != "" {
		t.Fatal("no debe quedar sesión tras un login rechazado")
	}
	if err := c.Login("ana", ""); err == nil {
		t.Fatal("sin contraseña debería dar error")
	}

	// Credenciales válidas: se recibe el token y se accede a un recurso protegido.
	if err := c.Login("ana", password); err != nil {
		t.Fatal(err)
	}
	if c.Username() != "ana" {
		t.Fatalf("usuario = %q, esperado ana", c.Username())
	}
	if _, err := c.Send("luis", "hola"); err != nil {
		t.Fatal(err)
	}

	// Al cerrar sesión se avisa al servicio de autenticación.
	c.Logout()
	if got := atomic.LoadInt32(logouts); got != 1 {
		t.Fatalf("llamadas a /auth/logout = %d, esperado 1", got)
	}
	if c.Username() != "" {
		t.Fatal("después de Logout no debe quedar usuario")
	}
}

func TestAuthServiceDown(t *testing.T) {
	chat := newServer(t)
	fake, _ := newFakeAuth(t, "x")
	url := fake.URL
	fake.Close() // se apaga el servicio de autenticación

	err := apiclient.NewWithAuth(chat.URL, url).Login("ana", "x")
	if err == nil {
		t.Fatal("se esperaba un error de conexión")
	}
	var apiErr *apiclient.APIError
	if errors.As(err, &apiErr) {
		t.Fatalf("debería ser un error de conexión, no una respuesta del servicio: %v", err)
	}
}
