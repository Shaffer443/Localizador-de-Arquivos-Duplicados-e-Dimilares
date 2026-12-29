Ele não passa por cima de permissão: o app age **com o usuário que o executa**, nas duas versões. Numa pasta de rede, quem decide é o servidor, com base no usuário usado para montar o compartilhamento. Sem permissão, a exclusão falha com `Permission denied` naquele arquivo e ele continua lá.

No Linux, para apagar um arquivo o que conta é ter **escrita e execução na pasta que o contém**, não no arquivo. Se a pasta tiver *sticky bit* (como o `/tmp`), em regra só o dono do arquivo, o dono da pasta ou o root apagam.

```bash
namei -l "/caminho/do/arquivo"                                  # permissões de cada nível
test -w "/caminho/da/pasta" && echo "pode" || echo "não pode"   # rode com o usuário do app
```

Há duas formas de trabalhar com um servidor:

**1. Montar o compartilhamento na sua máquina**, com um usuário que tenha escrita:

```bash
sudo mount -t cifs //servidor/pasta /mnt/pasta -o username=seu.usuario,domain=SERES10,uid=$(id -u),gid=$(id -g)
```

**2. Rodar o app no próprio servidor** e acessar por túnel SSH:

```bash
ssh -L 7894:localhost:7894 usuario@servidor
```

Para pastas grandes, prefiro a segunda. Pela rede, o scan precisa baixar cada arquivo inteiro para calcular o hash. No servidor, a leitura é local.

Cuidados:

- **Não rode com `sudo` só para contornar o erro.** O app não tem login e, como root, pode apagar qualquer coisa que o scan alcançar.
- **Mesmo compartilhamento montado em dois lugares:** se o scan pegar os dois, o mesmo arquivo aparece como duas "cópias". A trava não percebe, e apagar uma apaga o arquivo real. Escaneie só um dos caminhos.
- **Quarentena sem permissão de exclusão:** se a origem permite ler mas não apagar, a cópia pode ficar na quarentena mesmo aparecendo erro. O original permanece intacto.
- **Exclusão em rede normalmente não vai para a lixeira** do seu computador. A recuperação depende de o servidor ter lixeira ou backup.
