resource "openstack_compute_keypair_v2" "lab" {
  name       = "${var.name}-key"
  public_key = trimspace(file(pathexpand(var.ssh_public_key_file)))
}

resource "openstack_networking_secgroup_v2" "lab" {
  name        = "${var.name}-sg"
  description = "S3 coursework: SSH from explicit CIDR; optional restricted S3 ingress"
}

resource "openstack_networking_secgroup_rule_v2" "ssh" {
  direction         = "ingress"
  ethertype         = "IPv4"
  protocol          = "tcp"
  port_range_min    = 22
  port_range_max    = 22
  remote_ip_prefix  = var.ssh_allowed_cidr
  security_group_id = openstack_networking_secgroup_v2.lab.id
}

resource "openstack_networking_secgroup_rule_v2" "s3" {
  count             = var.s3_allowed_cidr == null ? 0 : 1
  direction         = "ingress"
  ethertype         = "IPv4"
  protocol          = "tcp"
  port_range_min    = 8333
  port_range_max    = 8333
  remote_ip_prefix  = var.s3_allowed_cidr
  security_group_id = openstack_networking_secgroup_v2.lab.id
}

resource "openstack_networking_port_v2" "lab" {
  name               = "${var.name}-port"
  network_id         = var.network_id
  admin_state_up     = true
  security_group_ids = [openstack_networking_secgroup_v2.lab.id]
}

resource "openstack_compute_instance_v2" "lab" {
  name      = var.name
  image_id  = var.image_id
  flavor_id = var.flavor_id
  key_pair  = openstack_compute_keypair_v2.lab.name

  # No S3/OpenStack credentials or private key are included in user-data.
  user_data = file("${path.module}/cloud-init.yaml")

  network {
    port = openstack_networking_port_v2.lab.id
  }
}

resource "openstack_networking_floatingip_v2" "lab" {
  count = var.floating_ip_pool == null ? 0 : 1
  pool  = var.floating_ip_pool
}

resource "openstack_networking_floatingip_associate_v2" "lab" {
  count       = var.floating_ip_pool == null ? 0 : 1
  floating_ip = openstack_networking_floatingip_v2.lab[0].address
  port_id     = openstack_networking_port_v2.lab.id
}
