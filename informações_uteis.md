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

---

Isso mesmo: o app só enxerga o que a máquina **onde o `python app.py` está rodando** enxerga. Abrir a página a partir do 10.4.0.5 não muda nada, porque o navegador é só a tela. Você tem duas opções.

## Opção A: app no 10.0.0.101, montando a pasta do 10.4.0.5

É o que você descreveu. No **10.0.0.101**:

```bash
sudo apt install cifs-utils smbclient
smbclient -L //10.4.0.5 -U 'SERES10\seu.usuario'    # lista os compartilhamentos

sudo mkdir -p /mnt/fs05
sudo mount -t cifs //10.4.0.5/NOME_DO_SHARE /mnt/fs05 \
  -o username=seu.usuario,domain=SERES10,uid=$(id -u),gid=$(id -g)
```

Na tela do app, escaneie `/mnt/fs05`. Ao terminar, rode `sudo umount /mnt/fs05`.

## Opção B: app rodando no próprio 10.4.0.5

Copie a pasta do projeto para lá e, no **10.4.0.5**:

```bash
sudo apt install python3-venv
cd ~/duplicate_finder
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```

No computador onde você vai **abrir o navegador**, crie o túnel e deixe o terminal aberto:

```bash
ssh -L 7895:localhost:7894 usuario@10.4.0.5
```

Depois acesse `http://localhost:7895` e informe o caminho **local do servidor**, como ele existe no 10.4.0.5. Usei 7895 para não conflitar, caso esse computador seja o 10.0.0.101, onde a 7894 já está ocupada.

## Qual usar

| | A: montar | B: rodar no 10.4.0.5 |
|---|---|---|
| Velocidade do scan | Baixa em pastas grandes, pois lê tudo pela rede | Alta, leitura em disco |
| Instalação no servidor de arquivos | Nenhuma | Python e Flask |
| Quem precisa de permissão | Usuário informado no `mount` | Usuário Linux que roda o app |

Para um teste pontual, use a **A**. Para limpar um volume grande, a **B**.

Nos dois casos, escolha uma quarentena **fora do compartilhamento**, senão os usuários podem ver ou mexer nos arquivos movidos. E se o app no 10.0.0.101 estiver aberto para a rede (`host="0.0.0.0"`), lembre que ele não tem login: qualquer pessoa que acesse a página pode apagar arquivos.
