package auth

import "errors"

var ErrInvalidToken = errors.New("token inválido o vencido")

var ErrUnavailable = errors.New("servicio de autenticación no disponible")

type Authenticator interface {
	Validate(token string) (string, error)
	UserExists(username string) bool
}
