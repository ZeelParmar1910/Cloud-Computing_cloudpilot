
terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = "eu-north-1"
}

# Existing CloudPilot worker launch template.
resource "aws_launch_template" "worker" {
  name = "cloudpilot-worker-template"
    description = "CloudPilot worker test"

  image_id      = "ami-0a925b514f77b3e1e"
  instance_type = "t3.micro"

  vpc_security_group_ids = [
    "sg-011245771a76b4dcb"
  ]

  metadata_options {
    http_tokens = "required"
  }

  lifecycle {
    prevent_destroy = true
  }
}

# Existing worker Auto Scaling Group.
resource "aws_autoscaling_group" "worker" {
  name = "cloudpilot-worker-asg"
  force_delete                     = false
  force_delete_warm_pool           = false
  ignore_failed_scaling_activities = false
  wait_for_capacity_timeout        = "10m"

  min_size         = 0
  max_size         = 5
  desired_capacity = 0

  vpc_zone_identifier = [
    "subnet-0ee10659c3aa80841",
    "subnet-008c9391862cef162",
    "subnet-03ae296f152716911"
  ]

  launch_template {
    id      = aws_launch_template.worker.id
    version = aws_launch_template.worker.latest_version
  }

  lifecycle {
    prevent_destroy = true
    ignore_changes  = [desired_capacity]
  }
}
