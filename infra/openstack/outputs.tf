output "instance_id" {
  description = "Created VM ID for the report and later cleanup."
  value       = openstack_compute_instance_v2.lab.id
}

output "private_ip" {
  description = "VM address on the tenant network; reachable via VPN/bastion as configured by the stand."
  value       = openstack_networking_port_v2.lab.all_fixed_ips[0]
}

output "ssh_host" {
  description = "Floating IP when requested, otherwise the tenant-network address."
  value       = var.floating_ip_pool == null ? openstack_networking_port_v2.lab.all_fixed_ips[0] : openstack_networking_floatingip_v2.lab[0].address
}

output "security_group_id" {
  value = openstack_networking_secgroup_v2.lab.id
}
