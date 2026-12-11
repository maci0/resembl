; ---- 10020830 ----
?_4275:
    push ebx
    push esi
    mov eax, dword [esp+18H]
    or eax, eax
    jnz ?_4276
    mov ecx, dword [esp+14H]
    mov eax, dword [esp+10H]
    xor edx, edx
    div ecx
    mov ebx, eax
    mov eax, dword [esp+0CH]
    div ecx
    mov edx, ebx
    jmp ?_4280
?_4276: mov ecx, eax
    mov ebx, dword [esp+14H]
    mov edx, dword [esp+10H]
    mov eax, dword [esp+0CH]
?_4277: shr ecx, 1
    rcr ebx, 1
    shr edx, 1
    rcr eax, 1
    or ecx, ecx
    jnz ?_4277
    div ebx
    mov esi, eax
    mul dword [esp+18H]
    mov ecx, eax
    mov eax, dword [esp+14H]
    mul esi
    add edx, ecx
    jc ?_4278
    cmp edx, dword [esp+10H]
    ja ?_4278
    jc ?_4279
    cmp eax, dword [esp+0CH]
    jbe ?_4279
?_4278: dec esi
?_4279: xor edx, edx
    mov eax, esi
?_4280: pop esi
    pop ebx
    ret 16
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
