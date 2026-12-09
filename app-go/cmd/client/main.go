// Cliente de consola del chat empresarial. Se ejecuta como un proceso
// independiente y se conecta al servidor por HTTP/JSON.
package main

import (
	"bufio"
	"context"
	"flag"
	"fmt"
	"net"
	"os"
	"strings"
	"sync/atomic"
	"time"

	"golang.org/x/term"

	"github.com/cayetano-c/chat-empresarial/app-go/internal/apiclient"
)

func main() {
	host := flag.String("host", "127.0.0.1", "dirección IP del servidor de chat")
	port := flag.String("port", "8080", "puerto del servidor de chat")
	authURL := flag.String("auth-url", "", "dirección del servicio de autenticación FastAPI (por ejemplo http://10.10.0.131:8000); vacío = modo de prueba, sin contraseña")
	flag.Parse()

	client := apiclient.NewWithAuth("http://"+net.JoinHostPort(*host, *port), *authURL)
	input := bufio.NewReader(os.Stdin)

	fmt.Println("=== Chat empresarial ===")
	if *authURL == "" {
		fmt.Println("(modo de prueba: sin contraseña. Usa -auth-url para iniciar sesión con FastAPI)")
	}
	for {
		name, ok := prompt(input, "\nUsuario (Enter vacío para salir): ")
		if !ok || name == "" {
			fmt.Println("Hasta luego.")
			return
		}
		password := ""
		if *authURL != "" {
			password, ok = promptPassword(input, "Contraseña: ")
			if !ok {
				fmt.Println("Hasta luego.")
				return
			}
		}
		if err := client.Login(name, password); err != nil {
			fmt.Println("Error:", err)
			continue
		}
		fmt.Printf("Sesión iniciada como %s.\n", client.Username())
		session(client, input)
	}
}

// session muestra el menú mientras el usuario tiene la sesión abierta.
// Los mensajes nuevos se consultan en segundo plano (goroutine) para que
// el menú no se congele esperando al servidor.
func session(client *apiclient.Client, input *bufio.Reader) {
	var expired atomic.Bool // lo activa la consulta en segundo plano si la sesión vence
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan struct{})
	go func() {
		defer close(done)
		pollMessages(ctx, client, &expired)
	}()
	defer func() {
		cancel()
		<-done // se espera a que termine la consulta antes de cerrar la sesión
		client.Logout()
		fmt.Println("Sesión cerrada.")
	}()

	for {
		fmt.Println("\n1) Enviar mensaje   2) Ver historial   3) Cerrar sesión")
		option, ok := prompt(input, "> ")
		if !ok {
			return
		}
		if expired.Load() {
			fmt.Println("Tu sesión venció. Inicia sesión de nuevo.")
			return
		}
		switch option {
		case "1":
			if sendMessage(client, input) {
				return
			}
		case "2":
			if showHistory(client, input) {
				return
			}
		case "3":
			return
		default:
			fmt.Println("Opción inexistente. Elige 1, 2 o 3.")
		}
	}
}

// pollMessages consulta cada 3 segundos si hay mensajes nuevos y los muestra.
func pollMessages(ctx context.Context, client *apiclient.Client, expired *atomic.Bool) {
	ticker := time.NewTicker(3 * time.Second)
	defer ticker.Stop()
	disconnected := false

	for {
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
			msgs, err := client.NewMessages()
			if err != nil {
				if apiclient.IsUnauthorized(err) {
					expired.Store(true)
					fmt.Println("\n[!] Tu sesión venció. Pulsa Enter para volver al inicio de sesión.")
					return
				}
				if !disconnected { // se avisa una sola vez, sin llenar la pantalla
					fmt.Printf("\n[!] Sin conexión con el servidor: %v\n", err)
					disconnected = true
				}
				continue
			}
			if disconnected {
				fmt.Println("\n[ok] Conexión recuperada.")
				disconnected = false
			}
			for _, m := range msgs {
				fmt.Printf("\n[nuevo] %s (%s): %s\n", m.From, m.CreatedAt.Format("15:04"), m.Text)
			}
		}
	}
}

// reportError muestra el error. Devuelve true si la sesión ya no es válida
// (401), para que el menú vuelva al inicio de sesión.
func reportError(err error) (expired bool) {
	if apiclient.IsUnauthorized(err) {
		fmt.Println("Tu sesión venció o ya no es válida. Inicia sesión de nuevo.")
		return true
	}
	fmt.Println("Error:", err)
	return false
}

func sendMessage(client *apiclient.Client, input *bufio.Reader) (expired bool) {
	to, _ := prompt(input, "Para: ")
	text, _ := prompt(input, "Mensaje: ")
	msg, err := client.Send(to, text)
	if err != nil {
		return reportError(err)
	}
	fmt.Printf("Mensaje enviado a %s (id %d).\n", msg.To, msg.ID)
	return false
}

// showHistory muestra el historial por páginas de 50 mensajes.
func showHistory(client *apiclient.Client, input *bufio.Reader) (expired bool) {
	with, _ := prompt(input, "Conversación con: ")
	for page := 1; ; page++ {
		msgs, err := client.History(with, page)
		if err != nil {
			return reportError(err)
		}
		if len(msgs) == 0 {
			if page == 1 {
				fmt.Println("Aún no hay mensajes.")
			}
			return false
		}
		for _, m := range msgs {
			fmt.Printf("[%s] %s: %s\n", m.CreatedAt.Format("02/01 15:04"), m.From, m.Text)
		}
		if len(msgs) < apiclient.PageSize {
			return false // última página
		}
		answer, _ := prompt(input, "Enter para la siguiente página, otra tecla para salir: ")
		if answer != "" {
			return false
		}
	}
}

// prompt muestra un texto y lee una línea. ok es false si se cerró la entrada (Ctrl+D).
func prompt(input *bufio.Reader, label string) (string, bool) {
	fmt.Print(label)
	line, err := input.ReadString('\n')
	if err != nil && line == "" {
		return "", false
	}
	return strings.TrimSpace(line), true
}

// promptPassword lee la contraseña sin mostrarla en pantalla.
// Si la entrada no es una terminal (por ejemplo, una prueba con datos
// redirigidos), la lee como una línea normal.
func promptPassword(input *bufio.Reader, label string) (string, bool) {
	fd := int(os.Stdin.Fd())
	if !term.IsTerminal(fd) {
		return prompt(input, label)
	}
	fmt.Print(label)
	password, err := term.ReadPassword(fd)
	fmt.Println()
	if err != nil {
		return "", false
	}
	return string(password), true
}
