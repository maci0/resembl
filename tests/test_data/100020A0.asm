; ---- 100020A0 ----
?_0118:
    sub esp, 20
    push ebx
    push ebp
    push esi
    push edi
    mov edi, dword [esp+28H]
    mov esi, dword [edi+24H]
    mov eax, dword [edi+74H]
    mov edx, dword [edi+64H]
    mov ecx, dword [edi+30H]
    mov ebp, dword [edi+70H]
    mov dword [esp+14H], eax
    mov eax, dword [edi+88H]
    lea ebx, [esi-106H]
    add ecx, edx
    cmp edx, ebx
    mov dword [esp+18H], eax
    jbe ?_0119
    sub edx, esi
    add edx, 262
    mov dword [esp+1CH], edx
    jmp ?_0120
?_0119: mov dword [esp+1CH], 0
?_0120: mov dl, byte [ecx+ebp-1H]
    lea ebx, [ecx+102H]
    mov byte [esp+28H], dl
    mov dl, byte [ecx+ebp]
    mov byte [esp+13H], dl
    mov edx, dword [edi+84H]
    cmp ebp, edx
    jc ?_0121
    shr dword [esp+14H], 2
?_0121: mov edx, dword [edi+6CH]
    cmp eax, edx
    mov dword [esp+20H], edx
    jbe ?_0122
    mov dword [esp+18H], edx
?_0122: mov esi, dword [esp+2CH]
?_0123: mov edx, dword [edi+30H]
    mov al, byte [esp+13H]
    add edx, esi
    cmp byte [edx+ebp], al
    jne ?_0126
    mov al, byte [esp+28H]
    cmp byte [edx+ebp-1H], al
    jne ?_0126
    mov al, byte [edx]
    cmp al, byte [ecx]
    jne ?_0126
    mov al, byte [edx+1H]
    inc edx
    cmp al, byte [ecx+1H]
    jne ?_0126
    add ecx, 2
    inc edx
?_0124: mov al, byte [ecx+1H]
    inc ecx
    inc edx
    cmp al, byte [edx]
    jnz ?_0125
    mov al, byte [ecx+1H]
    inc ecx
    inc edx
    cmp al, byte [edx]
    jnz ?_0125
    mov al, byte [ecx+1H]
    inc ecx
    inc edx
    cmp al, byte [edx]
    jnz ?_0125
    mov al, byte [ecx+1H]
    inc ecx
    inc edx
    cmp al, byte [edx]
    jnz ?_0125
    mov al, byte [ecx+1H]
    inc ecx
    inc edx
    cmp al, byte [edx]
    jnz ?_0125
    mov al, byte [ecx+1H]
    inc ecx
    inc edx
    cmp al, byte [edx]
    jnz ?_0125
    mov al, byte [ecx+1H]
    inc ecx
    inc edx
    cmp al, byte [edx]
    jnz ?_0125
    mov al, byte [ecx+1H]
    inc ecx
    inc edx
    cmp al, byte [edx]
    jnz ?_0125
    cmp ecx, ebx
    jc ?_0124
?_0125: mov edx, ecx
    lea ecx, [ebx-102H]
    sub edx, ebx
    add edx, 258
    cmp edx, ebp
    jle ?_0126
    mov eax, dword [esp+18H]
    mov dword [edi+68H], esi
    cmp edx, eax
    mov ebp, edx
    jge ?_0127
    mov al, byte [edx+ecx-1H]
    mov dl, byte [edx+ecx]
    mov byte [esp+28H], al
    mov byte [esp+13H], dl
?_0126: mov edx, dword [edi+2CH]
    mov eax, dword [edi+38H]
    and edx, esi
    xor esi, esi
    mov si, word [eax+edx*2]
    mov eax, dword [esp+1CH]
    cmp esi, eax
    jbe ?_0127
    mov eax, dword [esp+14H]
    dec eax
    mov dword [esp+14H], eax
    jne ?_0123
?_0127: mov eax, dword [esp+20H]
    cmp ebp, eax
    ja ?_0128
    mov eax, ebp
?_0128: pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 20
    ret
    nop
