# Debian: inicializacao e gerenciador de boot

Anotacoes sobre o que acontece quando o Debian inicia, verificadas no Debian 13
(trixie) com boot UEFI.

## Resumo

| Etapa | Nome | O que e |
|---|---|---|
| Firmware | **UEFI/BIOS** | inicia e escolhe o gerenciador de boot |
| Gerenciador de boot | **GRUB 2** | carrega o kernel Linux |
| Kernel | **Linux** (`/boot/vmlinuz-*`) | monta o sistema e inicia o PID 1 |
| Primeiro processo (PID 1) | **systemd** | o "init": gerencia servicos e o boot |
| Alvo de boot | **target** | ex.: `multi-user.target`, `graphical.target` (substituem os antigos *runlevels*) |
| Servicos | **units** (`.service`) | gerenciados por `systemctl` |

> Debian antigo usava **SysV init** (`/sbin/init`, scripts em `/etc/init.d/`).
> Desde o Debian 8 o padrao e o **systemd**.

## Gerenciador de boot: GRUB 2

- Nome: **GRUB** (GRand Unified Bootloader), versao 2.12 no Debian 13
- Pacotes: `grub-common`, `grub2-common`, `grub-efi-amd64` (UEFI)
- Menu de boot (gerado automaticamente): `/boot/grub/grub.cfg`
- Configuracao para editar: `/etc/default/grub`
- Aplicar mudancas: `sudo update-grub`

### Alternativas de gerenciador de boot no Debian

| Nome | Observacao |
|---|---|
| **GRUB 2** | padrao do Debian |
| **systemd-boot** | simples, apenas UEFI (antigo `gummiboot`) |
| **LILO** | antigo, quase em desuso |
| **rEFInd** | alternativo para UEFI, com interface grafica |

## Comandos uteis

```bash
# Qual e o processo 1 (init)
ps -p 1 -o comm=

# Alvo padrao de boot
systemctl get-default

# Servicos
systemctl list-units --type=service

# Entradas de boot da firmware UEFI (ordem)
efibootmgr -v

# Conteudo da configuracao do GRUB
cat /etc/default/grub

# Descobrir se o boot e UEFI ou Legacy
[ -d /sys/firmware/efi ] && echo UEFI || echo BIOS
```

## Verificacao feita nesta maquina

```text
$ ps -p 1 -o comm=
systemd

$ head -3 /etc/os-release
PRETTY_NAME="Debian GNU/Linux 13 (trixie)"
NAME="Debian GNU/Linux"
VERSION_ID="13"

$ dpkg -l | grep '^ii  grub'
grub-common 2.12-9+deb13u2
grub-efi-amd64 2.12-9+deb13u2
grub-efi-amd64-bin 2.12-9+deb13u2
grub-efi-amd64-signed 1+2.12+9+deb13u2
grub-efi-amd64-unsigned 2.12-9+deb13u2
grub2-common 2.12-9+deb13u2

$ [ -d /sys/firmware/efi ] && echo UEFI
UEFI
```
