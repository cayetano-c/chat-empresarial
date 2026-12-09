package auth

import (
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"net/http"
	"net/url"
	"strings"
	"time"
)

type FastAPIAuth struct {
	baseURL    string
	serviceKey string // clave compartida para consultar usuarios (variable AUTH_SERVICE_KEY)
	httpClient *http.Client
}

func NewFastAPIAuth(baseURL, serviceKey string) (*FastAPIAuth, error) {
	baseURL = strings.TrimRight(strings.TrimSpace(baseURL), "/")
	if baseURL == "" {
		return nil, errors.New("falta la dirección del servicio de autenticación")
	}
	if serviceKey == "" {
		return nil, errors.New("falta la clave de servicio: define la variable de entorno AUTH_SERVICE_KEY")
	}
	return &FastAPIAuth{
		baseURL:    baseURL,
		serviceKey: serviceKey,
		httpClient: &http.Client{Timeout: 3 * time.Second},
	}, nil
}

func (a *FastAPIAuth) Validate(token string) (string, error) {
	if token == "" {
		return "", ErrInvalidToken
	}
	req, err := http.NewRequest(http.MethodGet, a.baseURL+"/auth/validar", nil)
	if err != nil {
		return "", fmt.Errorf("%w: %v", ErrUnavailable, err)
	}
	req.Header.Set("Authorization", "Bearer "+token)

	resp, err := a.httpClient.Do(req)
	if err != nil {
		return "", fmt.Errorf("%w: %v", ErrUnavailable, err)
	}
	defer resp.Body.Close()

	switch resp.StatusCode {
	case http.StatusOK:
		var body struct {
			Username string `json:"username"`
		}
		if err := json.NewDecoder(resp.Body).Decode(&body); err != nil || body.Username == "" {
			return "", fmt.Errorf("%w: respuesta inesperada de /auth/validar", ErrUnavailable)
		}
		return body.Username, nil
	case http.StatusUnauthorized:
		return "", ErrInvalidToken
	default:
		return "", fmt.Errorf("%w: /auth/validar respondió %d", ErrUnavailable, resp.StatusCode)
	}
}

func (a *FastAPIAuth) UserExists(username string) bool {
	username = strings.ToLower(strings.TrimSpace(username))
	if username == "" {
		return false
	}
	req, err := http.NewRequest(http.MethodGet, a.baseURL+"/auth/usuarios/"+url.PathEscape(username), nil)
	if err != nil {
		return false
	}
	req.Header.Set("X-Service-Key", a.serviceKey)

	resp, err := a.httpClient.Do(req)
	if err != nil {
		log.Printf("no se pudo consultar el usuario en FastAPI: %v", err)
		return false
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		log.Printf("la consulta de usuario a FastAPI respondió %d", resp.StatusCode)
		return false
	}
	var body struct {
		Exists bool `json:"exists"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&body); err != nil {
		return false
	}
	return body.Exists
}

var _ Authenticator = (*FastAPIAuth)(nil)
