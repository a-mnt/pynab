# Nabaztag en Python pour Raspberry Pi

[![build (qemu)](https://github.com/nabaztag2018/pynab/actions/workflows/arm-runner.yml/badge.svg?branch=master)](https://github.com/nabaztag2018/pynab/actions/workflows/arm-runner.yml)
[![tests](https://github.com/nabaztag2018/pynab/actions/workflows/tests.yml/badge.svg?branch=master)](https://github.com/nabaztag2018/pynab/actions/workflows/tests.yml)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)
[![codecov](https://codecov.io/gh/nabaztag2018/pynab/branch/master/graph/badge.svg)](https://codecov.io/gh/nabaztag2018/pynab)
[![Twitter](https://img.shields.io/twitter/follow/nabaztagtagtag?label=Follow&style=social)](https://twitter.com/nabaztagtagtag)

## Cartes

Ce système est conçu pour deux cartes pour **Nabaztag** (v1) et **Nabaztag:Tag** (v2) :
- Une carte réalisée pour [Maker Faire 2018](https://paris.makerfaire.com/maker/entry/1285/), qui ne fonctionne qu'avec les Nabaztag (sans micro ni RFID).
- Une nouvelle version de la carte, proposée via les campagnes Ulule de [mai 2019](https://fr.ulule.com/le-retour-du-nabaztag/) et [octobre 2021](https://fr.ulule.com/l-eternel-retour-du-nabaztag/), qui fonctionne avec les Nabaztag et les Nabaztag:Tag (les micros sont sur la carte, ce qui permet aux Nabaztag de bénéficier aussi de la reconnaissance vocale).

Les schémas et fichiers de fabrication de ces deux cartes sont dans le repository [hardware](https://github.com/nabaztag2018/hardware), respectivement [`RPI_Nabaztag`](https://github.com/nabaztag2018/hardware/blob/master/RPI_Nabaztag.PDF) (2018) et [`tagtagtag_V2.0`](https://github.com/nabaztag2018/hardware/tree/master/tagtagtag_V2.0) (2019).

## Images

Les [releases](https://github.com/nabaztag2018/pynab/releases) sont des images de [Raspberry Pi OS](https://www.raspberrypi.org/software/operating-systems/) Lite ou [DietPi](https://dietpi.com/) avec Pynab pré-installé.

Les releases actuelles (>0.7.x) ne fonctionnent pas sur les cartes 2018 (cf [#44](https://github.com/nabaztag2018/pynab/issues/44)).

## Installation sur Raspberry Pi OS Trixie (pour développeurs!)

Prévu pour un Raspberry Pi Zero 2 W avec **Raspberry Pi OS Lite 32 bits (Trixie, Debian 13, Python 3.13)**. Le 32 bits est recommandé : le Zero 2 n'a que 512 Mo de mémoire.

### 0. Préparer la carte SD

Avec Raspberry Pi Imager : *Raspberry Pi OS (other)* → *Raspberry Pi OS Lite (32-bit)*, et dans les réglages : nom d'hôte, utilisateur (n'importe lequel), Wi-Fi, SSH. Puis se connecter en SSH. La mise à jour du système est faite par `bootstrap.sh`.

### 1. Tout installer avec `bootstrap.sh`

Le script fonctionne quel que soit le nom d'utilisateur (Pynab est installé dans `~/pynab`). Il installe les paquets, récupère le code, installe les pilotes, redémarre, puis termine l'installation tout seul après le redémarrage.

```sh
curl -fsSL https://raw.githubusercontent.com/a-mnt/pynab/trixie/bootstrap.sh -o bootstrap.sh
bash bootstrap.sh --hostname auto
```

Nom du lapin sur le réseau :
- sans option : nom choisi dans Raspberry Pi Imager, inchangé ;
- `--hostname auto` : `nabaztag.local`, ou `nabaztag2.local`, `nabaztag3.local`… si le nom est déjà pris par un autre lapin ;
- `--hostname nabaztag2` : ce nom.

Pour les cartes de la Maker Faire 2018 : `--makerfaire2018`.

Après le redémarrage, suivre la fin de l'installation avec `tail -f /var/log/pynab-bootstrap.log`. L'interface web est ensuite sur `http://<nom>.local/`.

### Installation pas à pas (alternative)

1. Paquets :

```sh
sudo apt-get install git gcc make device-tree-compiler swig \
  postgresql libpq-dev python3 python3-venv python3-dev gettext nginx \
  openssl libssl-dev libffi-dev libmpg123-dev libasound2-dev liblgpio-dev \
  alsa-utils xz-utils avahi-daemon avahi-utils logrotate
```

2. Code : `git clone -b trixie https://github.com/a-mnt/pynab.git && cd pynab`
3. Pilotes ([wm8960 - branche tagtagtag-sound](https://github.com/pguyot/wm8960/tree/tagtagtag-sound), [tagtagtag-ears](https://github.com/pguyot/tagtagtag-ears), [cr14](https://github.com/pguyot/cr14), [st25r391x](https://github.com/pguyot/st25r391x), avec les correctifs de `drivers/*.patch` pour les noyaux 6.12+) : `bash drivers/install.sh`, puis `sudo reboot`
4. Pynab : `bash install.sh` (ou `bash install.sh --makerfaire2018`)

### Différences avec les versions Buster/Bullseye

- Reconnaissance vocale : [Vosk](https://alphacephei.com/vosk/) remplace Kaldi + py-kaldi-asr, avec les mêmes modèles Nabaztag (`asr/*.tar.xz`, réorganisés par `asr/vosk-layout.sh` dans `/opt/vosk/model`).
- Compréhension des commandes : Snips NLU (qui ne s'installe plus) est remplacé par `nabd/nlu.py`, qui compare la phrase reconnue aux exemples des services (`*/nlu/intent_*.yaml`). Plus de modèle à entraîner : modifier les fichiers YAML suffit. Le test `nabd/tests/nlu_test.py` vérifie que toutes les phrases de la grammaire (`asr/nabaztag-grammar-*.jsgf`) sont comprises.
- Bouton : `rpi-lgpio` remplace `RPi.GPIO`, qui ne détecte plus les appuis avec les noyaux 6.6+.
- Configuration du démarrage dans `/boot/firmware/config.txt`.
- Outils de développement et de test séparés : `requirements-dev.txt` (installés par `bash install.sh test`).

## Mise à jour

A priori, cela fonctionne via l'interface web.
Si nécessaire, il est possible de le faire en ligne de commande avec :
```sh
cd pynab
bash upgrade.sh
```

## NabBlockly

[NabBlockly](https://github.com/pguyot/nabblockly), une interface de programmation des chorégraphies du lapin par blocs, est installé sur les images des releases depuis la 0.6.3b et fonctionne sur le port [8080](http://nabaztag.local:8080/). L'installation est possible sur le port 80 en modifiant la configuration de Nginx.

## Architecture

Voir le [protocole nabd](PROTOCOL.md)

- `nabd` : démon qui gère le lapin (e/s, chorégraphies)
- `nab8balld` : démon pour le service gourou
- `nabairqualityd` : démon pour le service de qualité de l'air
- `nabclockd` : démon pour le service horloge
- `nabsurprised` : démon pour le service surprises
- `nabtaichid` : démon pour le service taichi
- `nabmastodond` : démon pour le service mastodon
- `nabweatherd` : démon pour le service météo
- `nabiftttd` : démon pour le service IFTTT
- `nabradio` : démon pour le service radio (webradios pilotées depuis l'interface web, par tag RFID ou en tournant l'oreille droite)
- `nabwebhook` : démon pour le service webhook (appel d'une URL à la détection d'un tag RFID)
- `nabweb` : interface web pour la configuration

## Contribution

Vos contributions sont toujours les bienvenues ! Veuillez d'abord consulter les [directives de contribution](CONTRIBUTING.md).
