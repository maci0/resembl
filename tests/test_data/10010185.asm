; ---- 10010185 ----
?_1854:
    mov eax, dword [edi+5DH]
    push 202
    push 0
    push 1
    push eax
    call ?_2482
    add esp, 16
    test eax, eax
    jz ?_1857
?_1855: mov ecx, dword [eax+2AH]
    mov edx, dword [ebx+1H]
    cmp ecx, edx
    jz ?_1856
    call ?_2461
    test eax, eax
    jnz ?_1855
    jmp ?_1857
?_1856: test eax, eax
    jnz ?_1859
?_1857: mov edx, dword [edi+1H]
    push 1
    push 202
    push edx
    call ?_2524
    add esp, 12
    test eax, eax
    jnz ?_1858
    pop edi
    pop esi
    mov eax, 1
    pop ebx
    ret
?_1858: xor edx, edx
    mov dl, byte [esi+3H]
    mov ecx, edx
    shl ecx, 4
    add ecx, edx
    shl ecx, 8
    add ecx, edx
    shl ecx, 4
    add ecx, edx
    mov edx, dword [eax+2H]
    lea ecx, [ecx+ecx*8]
    mov dword [?_5768+ecx*4], edx
?_1859: lea ecx, [esi+18H]
    lea edx, [eax+1CH]
    mov bl, byte [eax+37H]
    mov edi, dword [ecx]
    mov dword [edx], edi
    mov edi, dword [ecx+4H]
    mov dword [edx+4H], edi
    mov edi, dword [ecx+8H]
    mov dword [edx+8H], edi
    mov cx, word [ecx+0CH]
    mov word [edx+0CH], cx
    mov edx, dword [esi+26H]
    mov dword [eax+2AH], edx
    mov ecx, dword [esi+2EH]
    mov dword [eax+32H], ecx
    mov dl, byte [esi+32H]
    mov byte [eax+36H], dl
    mov cl, byte [esi+33H]
    add bl, cl
    mov cl, bl
    mov byte [eax+37H], bl
    cmp cl, 100
    jbe ?_1860
    mov ecx, 100
    pop edi
    mov byte [eax+37H], cl
    pop esi
    xor eax, eax
    pop ebx
    ret
