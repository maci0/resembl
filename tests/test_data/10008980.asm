; ---- 10008980 ----
?_0872:
    xor ecx, ecx
    cmp edx, ecx
    jle ?_0873
    mov edx, dword [eax+8H]
    mov esi, dword [eax+14H]
    mov bl, byte [eax+16B0H]
    mov byte [edx+esi], bl
    mov edx, dword [eax+14H]
    inc edx
    mov dword [eax+14H], edx
?_0873: pop esi
    mov word [eax+16B0H], cx
    mov dword [eax+16B4H], ecx
    pop ebx
    ret
    nop
    nop
    nop
    nop
