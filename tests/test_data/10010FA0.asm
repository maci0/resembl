; ---- 10010FA0 ----
?_1970:
    push ecx
    push ebx
    push esi
    mov esi, dword [esp+10H]
    push edi
    lea ecx, [esp+0CH]
    mov eax, dword [esi+8H]
    push eax
    push 0
    push 0
    push ecx
    call ?_2425
    mov edx, dword [esp+1CH]
    add esp, 16
    test edx, edx
    je ?_1980
    mov ax, word [edx+27H]
    cmp ax, 65535
    je ?_1980
    and eax, 0FFFFH
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea eax, [eax+eax*8]
    lea ecx, [?_5632+eax*4]
    mov eax, dword [?_5547]
    cmp ecx, eax
    je ?_1980
    xor ecx, ecx
    mov edi, dword [?_5668]
    mov cl, byte [edx]
    add edi, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*2]
    cmp byte [edi+eax*4], 29
    jz ?_1971
    pop edi
    pop esi
    mov eax, 4294967294
    pop ebx
    pop ecx
    ret
?_1971: mov edi, dword [edx+65H]
    test edi, edi
    jnz ?_1972
    pop edi
    pop esi
    mov eax, 4294967293
    pop ebx
    pop ecx
    ret
?_1972: mov ecx, dword [esi+0CH]
    push ecx
    push edi
    call ?_1891
    add esp, 8
    test eax, eax
    jnz ?_1973
    pop edi
    pop esi
    mov eax, 4294967292
    pop ebx
    pop ecx
    ret
?_1973: mov edx, dword [esi+4H]
    lea eax, [esp+14H]
    push edx
    push eax
    push 0
    push 0
    call ?_2425
    mov eax, dword [esp+24H]
    add esp, 16
    test eax, eax
    jnz ?_1974
    pop edi
    pop esi
    mov eax, 4294967290
    pop ebx
    pop ecx
    ret
?_1974: mov cl, byte [esi+10H]
    mov edx, dword [esi+0CH]
    push ecx
    push edx
    push edi
    call ?_1900
    add esp, 12
    test eax, eax
    je ?_1979
    mov ebx, dword [esp+14H]
    mov cx, word [eax+8H]
    cmp cx, word [ebx+50H]
    jne ?_1979
    mov edi, dword [eax+10H]
    mov eax, dword [esi+0CH]
    xor ecx, ecx
    push ebp
    mov esi, dword [?_4926+eax*4]
    mov edx, edi
    test esi, esi
    jle ?_1978
    mov eax, edi
?_1975: cmp dword [edx], -1
    jz ?_1978
    cmp dword [eax], -1
    jz ?_1977
    mov ebp, dword [edx+40H]
    cmp ebp, dword [eax+40H]
    jle ?_1976
    mov edx, eax
?_1976: inc ecx
    add eax, 68
    cmp ecx, esi
    jl ?_1975
    jmp ?_1978
?_1977: mov edx, ecx
    shl edx, 4
    add edx, ecx
    lea edx, [edi+edx*4]
?_1978: mov eax, dword [ebx+4H]
    lea ebx, [edx+4H]
    mov dword [edx], eax
    mov ecx, dword [esp+18H]
    xor eax, eax
    pop ebp
    lea edi, [ecx+30H]
    or ecx, 0FFFFFFFFH
    repne scasb
    not ecx
    sub edi, ecx
    mov eax, ecx
    mov esi, edi
    mov edi, ebx
    lea ebx, [edx+14H]
    shr ecx, 2
    rep movsd
    mov ecx, eax
    xor eax, eax
    and ecx, 03H
    rep movsb
    mov ecx, dword [esp+14H]
    lea edi, [ecx+40H]
    or ecx, 0FFFFFFFFH
    repne scasb
    not ecx
    sub edi, ecx
    mov eax, ecx
    mov esi, edi
    mov edi, ebx
    shr ecx, 2
    rep movsd
    mov ecx, eax
    lea eax, [edx+24H]
    and ecx, 03H
    rep movsb
    mov ecx, dword [esp+14H]
    pop edi
    add ecx, 128
    mov esi, dword [ecx]
    mov dword [eax], esi
    pop esi
    mov cl, byte [ecx+4H]
    pop ebx
    mov byte [eax+4H], cl
    mov ecx, dword [esp+8H]
    xor eax, eax
    mov al, byte [ecx+167H]
    mov dword [edx+2CH], eax
    mov ecx, dword [esp+8H]
    xor eax, eax
    mov al, byte [ecx+0DH]
    mov dword [edx+30H], eax
    mov ecx, dword [esp+8H]
    xor eax, eax
    mov al, byte [ecx+164H]
    mov dword [edx+34H], eax
    mov ecx, dword [esp+8H]
    xor eax, eax
    mov al, byte [ecx+9H]
    mov dword [edx+38H], eax
    mov eax, dword [?_5628]
    mov dword [edx+40H], eax
    mov ecx, dword [esp+8H]
    mov eax, dword [ecx+18CH]
    mov dword [edx+3CH], eax
    xor eax, eax
    pop ecx
    ret
?_1979: pop edi
    pop esi
    mov eax, 4294967289
    pop ebx
    pop ecx
    ret
