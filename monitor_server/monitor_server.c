/* COPYRIGHT NOTICE OF MONITOR.C 
 * Adapted from PyRPL monitor_server.c
 * 
 * Simple program to read/write from/to any location in FPGA memory.
 * 
 * Communication protocol:
 * - Client sends 8 bytes: [cmd, reserved, n_low, n_high, addr0-3]
 *   cmd: 'r'=read, 'w'=write, 'c'=close
 *   n: number of 4-byte words (max 65535)
 *   addr: 32-bit address
 * - For read: server sends 4*n bytes
 * - For write: server receives 4*n bytes, writes, sends 8-byte ack
 */

#define _GNU_SOURCE

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <errno.h>
#include <stdint.h>

void error(const char *msg);

#define FATAL do { fprintf(stderr,"Error at line %d, file %s (%d) [%s]\n", __LINE__, __FILE__, errno, strerror(errno)); \
 error("FATAL ERROR"); exit(1); } while(0)

#define MAP_SIZE 131072UL
#define MAP_MASK (MAP_SIZE - 1)
#define MAX_LENGTH 65535

unsigned long* read_values(unsigned long a_addr, unsigned long* a_values_buffer, unsigned long a_len);
void write_values(unsigned long a_addr, unsigned long* a_values, unsigned long a_len);

int sockfd;
int newsockfd;

void error(const char *msg)
{
    perror(msg);
    if (newsockfd >= 0) close(newsockfd); 
    if (sockfd >= 0) close(sockfd);
    exit(-1);
}

int main(int argc, char *argv[])
{
    int portno;
    unsigned int data_length;
    unsigned long address;
    socklen_t clilen;

    char data_buffer[8+sizeof(unsigned long)*MAX_LENGTH];
    unsigned long * rw_buffer =(unsigned long*)&(data_buffer[8]);
    char* buffer = (char*)&(data_buffer[0]);
    
    struct sockaddr_in serv_addr, cli_addr;
    int n;
    
    if (argc < 2) {
        fprintf(stderr,"ERROR, no port provided\n");
        exit(1);
    }
    
    sockfd = socket(AF_INET, SOCK_STREAM, 0);
    if (sockfd < 0) 
        error("ERROR opening socket");
    
    int enable = 1;
    if (setsockopt(sockfd,SOL_SOCKET,SO_REUSEADDR,&enable,sizeof(int))<0)
        error("setsockopt(SO_REUSEADDR) failed");
    
    bzero((char *) &serv_addr, sizeof(serv_addr));
    portno = atoi(argv[1]);
    serv_addr.sin_family = AF_INET;
    serv_addr.sin_addr.s_addr = INADDR_ANY;
    serv_addr.sin_port = htons(portno);
    
    if (bind(sockfd, (struct sockaddr *) &serv_addr, sizeof(serv_addr)) < 0) 
        error("ERROR on binding");
    
    listen(sockfd,5);
    clilen = sizeof(cli_addr);
    newsockfd = accept(sockfd, (struct sockaddr *) &cli_addr, &clilen);
    if (newsockfd < 0) 
        error("ERROR on accept");
    else
        printf("Incoming client connection accepted!\n");
    
    // Service loop
    while (1) {
        // Read header from client
        bzero(buffer,8);
        n = recv(newsockfd,buffer,8,MSG_WAITALL);
        if (n < 0) error("ERROR reading from socket");
        if (n != 8) error("ERROR reading from socket - incorrect header length");
        
        // Interpret header
        address = ((unsigned long*)buffer)[1];
        data_length = buffer[2]+(buffer[3]<<8);
        if (data_length > MAX_LENGTH)
            data_length = MAX_LENGTH;
        if (data_length == 0)
            continue;
        
        // Handle commands
        if (buffer[0] == 'r') { // read from FPGA
            read_values(address, rw_buffer, data_length);
            n = send(newsockfd,(void*)data_buffer,data_length*sizeof(unsigned long)+8,0);
            if (n < 0) error("ERROR writing to socket");
            if (n != data_length*sizeof(unsigned long)+8) 
                error("ERROR wrote incorrect number of bytes to socket");
        }
        else if (buffer[0] == 'w') { // write to FPGA
            n = recv(newsockfd,(void*)rw_buffer,data_length*sizeof(unsigned long),MSG_WAITALL);
            if (n < 0) error("ERROR reading from socket");
            if (n != data_length*sizeof(unsigned long)) 
                error("ERROR read incorrect number of bytes from socket");
            write_values(address, rw_buffer, data_length);
            n=send(newsockfd,buffer,8,0);
            if (n != 8) error("ERROR control sequence mirror incorrectly transmitted");
        }
        else if (buffer[0] == 'c') break; // close
        else error("ERROR unknown control character");
    }
    
    close(newsockfd); 
    close(sockfd);
    return 0; 
}

unsigned long* read_values(unsigned long a_addr, unsigned long* a_values_buffer, unsigned long a_len) {
    int fd = -1;
    void* map_base;
    
    if((fd = open("/dev/mem", O_RDWR | O_SYNC)) == -1) FATAL;
    map_base = mmap(0, MAP_SIZE, PROT_READ | PROT_WRITE, MAP_SHARED, fd, a_addr & ~MAP_MASK);
    if(map_base == (void *) -1) FATAL;
    
    void* virt_addr = map_base + (a_addr & MAP_MASK);
    unsigned long i;
    for (i = 0; i < a_len; i++) {
        a_values_buffer[i] = ((unsigned long*) virt_addr)[i];
    }

    if (map_base != (void*)(-1)) {
        if(munmap(map_base, MAP_SIZE) == -1) FATAL;
    }
    if (fd != -1) {
        close(fd);
    }
    return a_values_buffer;
}

void write_values(unsigned long a_addr, unsigned long* a_values, unsigned long a_len) {
    int fd = -1;
    void* map_base;
    
    if((fd = open("/dev/mem", O_RDWR | O_SYNC)) == -1) FATAL;
    map_base = mmap(0, MAP_SIZE, PROT_READ | PROT_WRITE, MAP_SHARED, fd, a_addr & ~MAP_MASK);
    if(map_base == (void *) -1) FATAL;
    
    void* virt_addr = map_base + (a_addr & MAP_MASK);
    unsigned long i;
    for (i = 0; i < a_len; i++) {
        ((unsigned long *) virt_addr)[i] = a_values[i];
    }
    
    if (map_base != (void*)(-1)) {
        if(munmap(map_base, MAP_SIZE) == -1) FATAL;
    }
    if (fd != -1) {
        close(fd);
    }
}
