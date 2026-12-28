// Valida as roles de uma release no módulo Go fixado pela CI.
package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"strings"

	"gopkg.in/yaml.v3"
)

var bindingName = regexp.MustCompile(`^[a-z][a-z0-9_]{0,31}$`)

func main() {
	if len(os.Args) != 2 {
		fmt.Fprintln(os.Stderr, "uso: validate_role <diretório-dos-assets>")
		os.Exit(2)
	}
	if err := validateRelease(os.Args[1]); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func validateRelease(dir string) error {
	index, err := os.ReadFile(filepath.Join(dir, "index.json"))
	if err != nil {
		return err
	}
	var release struct {
		Actions []struct {
			ID     string `json:"id"`
			Effect string `json:"effect"`
		} `json:"actions"`
	}
	if err := json.Unmarshal(index, &release); err != nil {
		return err
	}
	for _, action := range release.Actions {
		path := filepath.Join(dir, action.ID+".role.yaml")
		source, err := os.ReadFile(path)
		if err != nil {
			return err
		}
		if err := validateRole(source, action.Effect); err != nil {
			return fmt.Errorf("%s: %w", path, err)
		}
	}
	return nil
}

func validateRole(source []byte, effect string) error {
	decoder := yaml.NewDecoder(bytes.NewReader(source))
	var doc yaml.Node
	if err := decoder.Decode(&doc); err != nil {
		return err
	}
	var extra yaml.Node
	switch err := decoder.Decode(&extra); {
	case err == nil:
		return errors.New("esperado um único documento YAML")
	case !errors.Is(err, io.EOF):
		return err
	}
	if len(doc.Content) != 1 || doc.Content[0].Kind != yaml.MappingNode {
		return errors.New("a role deve ser um mapa YAML")
	}
	if err := checkNode(&doc); err != nil {
		return err
	}
	var role map[string]any
	if err := doc.Decode(&role); err != nil {
		return err
	}
	access, _ := role["access"].(string)
	if access != "read_only" && access != "read_write" {
		return errors.New("access deve ser read_only ou read_write")
	}
	if effect == "write" && access != "read_write" {
		return errors.New("effect: write exige access: read_write")
	}
	selectors := 0
	for field, value := range role {
		switch field {
		case "host", "jump_host":
			if !nonBlank(value) {
				return fmt.Errorf("%s deve ser um texto não vazio e sem NUL", field)
			}
			if field == "host" {
				selectors++
			}
		case "hosts", "tags":
			if !textList(value, true) {
				return fmt.Errorf("%s deve ser uma lista não vazia de textos distintos", field)
			}
			selectors++
		case "exclude":
			exclusions, ok := value.(map[string]any)
			if !ok {
				return errors.New("exclude deve ser um mapa")
			}
			for key, list := range exclusions {
				if (key != "hosts" && key != "tags") || !textList(list, false) {
					return fmt.Errorf("exclude.%s inválido", key)
				}
			}
		case "values":
			values, ok := value.(map[string]any)
			if !ok {
				return errors.New("values deve ser um mapa")
			}
			for key, text := range values {
				if !bindingName.MatchString(key) || !nonBlank(text) {
					return fmt.Errorf("values.%s: nome ou texto inválido", key)
				}
			}
		case "access":
			// Acesso validado acima com o efeito do índice.
		default:
			return fmt.Errorf("campo desconhecido %q", field)
		}
	}
	if selectors != 1 {
		return errors.New("a role deve declarar exatamente um entre host, hosts e tags")
	}
	return nil
}

func checkNode(node *yaml.Node) error {
	if node.Anchor != "" || node.Kind == yaml.AliasNode {
		return fmt.Errorf("linha %d: âncoras e aliases YAML não são aceitos", node.Line)
	}
	if node.Kind == yaml.MappingNode {
		for i := 0; i < len(node.Content); i += 2 {
			key := node.Content[i]
			if key.Kind != yaml.ScalarNode || key.ShortTag() != "!!str" {
				return fmt.Errorf("linha %d: a chave deve ser um texto", key.Line)
			}
		}
	}
	for _, child := range node.Content {
		if err := checkNode(child); err != nil {
			return err
		}
	}
	return nil
}

func nonBlank(value any) bool {
	text, ok := value.(string)
	return ok && strings.TrimSpace(text) != "" && !strings.ContainsRune(text, 0)
}

func textList(value any, requireItems bool) bool {
	items, ok := value.([]any)
	if !ok || (requireItems && len(items) == 0) {
		return false
	}
	seen := make(map[string]bool, len(items))
	for _, item := range items {
		if !nonBlank(item) {
			return false
		}
		text := item.(string)
		if seen[text] {
			return false
		}
		seen[text] = true
	}
	return true
}
