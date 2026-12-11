; ---- 100088A0 ----
?_0868:
    mov eax, dword [esp+4H]
    push ebx
    mov ecx, dword [eax+16B4H]
    cmp ecx, 16
    jnz ?_0869
    mov ecx, dword [eax+8H]
    mov edx, dword [eax+14H]
    mov bl, byte [eax+16B0H]
    push esi
    mov byte [ecx+edx], bl
    mov edx, dword [eax+14H]
    mov esi, dword [eax+8H]
    inc edx
    mov dword [eax+14H], edx
    mov ecx, edx
    xor edx, edx
    mov dl, byte [eax+16B1H]
    mov byte [esi+ecx], dl
    mov ecx, dword [eax+14H]
    inc ecx
    pop esi
    mov dword [eax+14H], ecx
    xor ecx, ecx
    mov word [eax+16B0H], cx
    mov dword [eax+16B4H], ecx
    pop ebx
    ret
