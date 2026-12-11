; ---- 10010D10 ----
?_1955:
    sub esp, 16
    xor ecx, ecx
    mov edx, dword [?_5668]
    push ebx
    push ebp
    mov ebp, dword [esp+1CH]
    push esi
    push edi
    mov cl, byte [ebp]
    mov ebx, dword [ebp+65H]
    add edx, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*2]
    lea esi, [edx+eax*4]
    mov al, byte [edx+eax*4]
    cmp al, 29
    jnz ?_1956
    xor edi, edi
    cmp ebx, edi
    jz ?_1956
    mov eax, dword [ebx+4H]
    cmp eax, 3
    jge ?_1956
    xor ecx, ecx
    mov cl, byte [esi+247H]
    sub ecx, eax
    cmp ecx, 1
    jnz ?_1956
    push ebp
    mov dword [ebp+65H], edi
    call ?_1936
    add esp, 4
    cmp eax, edi
    jnz ?_1957
    mov dword [ebp+65H], ebx
?_1956: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 16
    ret
