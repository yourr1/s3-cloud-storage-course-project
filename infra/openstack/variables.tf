variable "name" {
  description = "Prefix for resources created only for this laboratory."
  type        = string
  default     = "s3-cloud-lab"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,40}$", var.name))
    error_message = "Use 3-41 lowercase letters, digits, or hyphens, starting with a letter."
  }
}

variable "network_id" {
  description = "Existing tenant network UUID with DHCP, DNS, and Internet egress."
  type        = string
}

variable "image_id" {
  description = "Existing Ubuntu Server 24.04 cloud image UUID (cloud-init and ubuntu user)."
  type        = string
}

variable "flavor_id" {
  description = "Existing VM flavor ID; suggested minimum: 2 vCPU, 4 GiB RAM, 20 GiB disk."
  type        = string
}

variable "ssh_public_key_file" {
  description = "Local path to the SSH public key, never the private key."
  type        = string
}

variable "ssh_allowed_cidr" {
  description = "IPv4 source CIDR allowed to use SSH; usually your public address followed by /32."
  type        = string

  validation {
    condition     = can(cidrnetmask(var.ssh_allowed_cidr)) && !endswith(var.ssh_allowed_cidr, "/0")
    error_message = "Supply an IPv4 CIDR narrower than /0; there is no world-open default."
  }
}

variable "s3_allowed_cidr" {
  description = "Optional IPv4 source CIDR for direct S3 on 8333. Null keeps S3 closed; use SSH tunneling."
  type        = string
  default     = null

  validation {
    condition     = var.s3_allowed_cidr == null ? true : (can(cidrnetmask(var.s3_allowed_cidr)) && !endswith(var.s3_allowed_cidr, "/0"))
    error_message = "Use null or an IPv4 CIDR narrower than /0. Direct HTTP requires an isolated trusted network."
  }
}

variable "floating_ip_pool" {
  description = "Existing external network name. Null skips floating IP creation (VPN/private network access)."
  type        = string
  default     = null
}
