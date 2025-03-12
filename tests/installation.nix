{
  inputs,
  pkgs,
  ...
}: let
in
  pkgs.nixosTest {
    name = "installation-test";

    nodes.installer = {
      imports = [
        ../modules/default.nix
      ];
      _module.args = {
        inherit inputs;
        self = inputs.self;
      };

      systemd.services.sp-installer.environment.TEST = "1"; # Disable network check.

      virtualisation.emptyDiskImages = [8096];
      virtualisation.memorySize = 3000;

      nix.settings.substitute = false; # make test a bit faster

      services.openssh = {
        enable = true;
        settings = {
          PermitRootLogin = "yes";
          PermitEmptyPasswords = "yes";
        };
      };
      security.pam.services.sshd.allowNullPassword = true;
      virtualisation.forwardPorts = [
        {
          from = "host";
          host.port = 2222;
          guest.port = 22;
        }
      ];
    };
    nodes.client = {
      pkgs,
      nodes,
      ...
    }: let
      installerIP = (builtins.head (nodes.installer.networking.interfaces.eth1.ipv4.addresses)).address;
    in {
      environment.systemPackages = let
        install-test =
          pkgs.writers.writePython3Bin "install-test"
          {
            libraries = with pkgs.python3Packages; [
              requests
              websockets
            ];
            flakeIgnore = ["E501" "E121"];
            #doCheck = false;
          }
          ''
            import requests
            from urllib.parse import urlparse, parse_qs
            import sys
            import time
            import ssl
            from websockets.sync.client import connect

            url = urlparse(sys.argv[1])
            query = parse_qs(url.query)

            print(sys.argv, url, query, file=sys.stderr)
            assert url.scheme == "selfprivacy"
            assert url.netloc == "install-non-managed"

            installer_ip = query['ip'][0]
            token = query['token'][0]

            ssl_context = ssl.create_default_context()
            ssl_context.check_hostname = False
            ssl_context.verify_mode = ssl.CERT_NONE

            time.sleep(2)


            def check_manifest():
                r = requests.get(
                    'https://${installerIP}/v1/manifest',
                    headers={"Authorization": f"Bearer {token}"},
                    verify=False
                )

                json = r.json()

                print('/v1/manifest', json, file=sys.stderr)

                assert json['hardware']['cpu_cores'] == 1

                assert any(
                    map(lambda x: x['name'] == "vdb", json['hardware']['blockdevices'])
                )


            check_manifest()

            r = requests.post(
                'https://${installerIP}/v1/install',
                headers={"Authorization": f"Bearer {token}"},
                verify=False,
                json={
                  "diskoConfiguration": {
                    "disk": {
                      "main": {
                        "device": "/dev/vdb",
                        "type": "disk",
                        "content": {
                          "type": "gpt",
                          "partitions": {
                            "ESP": {
                              "type": "EF00",
                              "size": "200M",
                              "content": {
                                "type": "filesystem",
                                "format": "vfat",
                                "mountpoint": "/boot",
                              }
                            },
                            "root": {
                              "size": "100%",
                              "content": {
                                "type": "filesystem",
                                "format": "ext4",
                                "mountpoint": "/"
                              }
                            }
                          }
                        },
                      }
                    },
                  },
                  "efiPartitionLabel": "disk-main-esp",
                  "systemPartitionLabel": "disk-main-root",
                  "volumeLabels": [],
                  "hostname": "hostplaceholder",
                  "domain": "dummy.site",
                  "rootSshKeys": [
                    ""  # This is a hack.
                  ],
                  "timezone": "Europe/Uzhgorod",
                  "user": {
                    "username": "placeholder",
                    "hashedPassword": "$6$aaaaaaaaaaaaaaa$aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                    "sshKeys": []
                  },
                  "dns": {
                    "fqdn": "dummy.site",
                    "provider": "CLOUDFLARE",
                    "token": "selfprivacy",
                    "tokenId": None,
                    "useStagingACME": False
                  }
                }
            )

            time.sleep(1000)

            # we're using very old nixpkgs, in new websockets ssl_context is renamed to ssl
            print("wss://${installerIP}/v1/status", file=sys.stderr)
            with connect(
                "wss://${installerIP}/v1/status",
                ssl_context=ssl_context
            ) as websocket:
                while True:
                    print(websocket.recv(), file=sys.stderr)
          '';
      in [
        install-test
      ];
    };

    testScript = ''
      import subprocess

      def create_test_machine(
          oldmachine=None, **kwargs
      ):  # taken from <nixpkgs/nixos/tests/installer.nix>
          start_command = [
              "${pkgs.qemu_test}/bin/qemu-kvm",
              "-cpu",
              "max",
              "-m",
              "1024",
              "-virtfs",
              "local,path=/nix/store,security_model=none,mount_tag=nix-store",
              "-drive",
              f"file={oldmachine.state_dir}/empty0.qcow2,id=drive1,if=none,index=1,werror=report",
              "-device",
              "virtio-blk-pci,drive=drive1",
          ]
          machine = create_machine(start_command=" ".join(start_command), **kwargs)
          driver.machines.append(machine)
          return machine

      print(installer.succeed("tty"))

      start_all()

      installer.wait_for_open_port(443)

      installer.screenshot("installer-prompt.png")

      qr_scanner_result = subprocess.run(["${inputs.nixpkgs-tests.legacyPackages.x86_64-linux.qrtool}/bin/qrtool", "decode", f"{installer.out_dir}/installer-prompt.png"], capture_output=True, check=True)
      installation_link = qr_scanner_result.stdout.decode("utf-8")

      print(installation_link)

      client.succeed(f"install-test '{installation_link}'")




      #machine.succeed("/bin/disko-install --disk main /dev/vdb --extra-files /tmp/age.key /var/lib/secrets/age.key --flake #testmachine")
      # test idempotency
      #machine.succeed("/bin/disko-install --mode mount --disk main /dev/vdb --flake #testmachine")
      #installer.shutdown()

      #new_machine = create_test_machine(oldmachine=machine, name="after_install")
      #new_machine.start()
      #name = new_machine.succeed("hostname").strip()
      #assert name == "disko-machine", f"expected hostname 'disko-machine', got {name}"
      #permission = new_machine.succeed("stat -c %a /var/lib/secrets/age.key").strip()
      #assert permission == "600", f"expected permission 600 on /var/lib/secrets/age.key, got {permission}"
    '';
  }
