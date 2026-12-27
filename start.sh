podman run -dit --replace --name faldon-map -p 8090:80 -v $PWD/public:/usr/local/apache2/htdocs/ httpd:2.4
