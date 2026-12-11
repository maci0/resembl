; ---- 100076E0 ----
?_0759:
    mov eax, dword [esp+4H]
    push ebx
    push ebp
    push esi
    mov esi, dword [esp+18H]
    mov edx, dword [eax+1448H]
    push edi
    mov ebp, dword [eax+esi*4+0B54H]
    lea ecx, [esi+esi]
    cmp ecx, edx
    mov dword [esp+14H], ebp
    jg ?_0767
    mov edi, dword [esp+18H]
?_0760: jge ?_0763
    mov esi, dword [eax+ecx*4+0B58H]
    mov ebp, dword [eax+ecx*4+0B54H]
    mov dx, word [edi+esi*4]
    mov bx, word [edi+ebp*4]
    cmp dx, bx
    jc ?_0761
    jnz ?_0762
    mov dl, byte [esi+eax+1450H]
    mov bl, byte [eax+ebp+1450H]
    cmp dl, bl
    ja ?_0762
?_0761: inc ecx
?_0762: mov ebp, dword [esp+14H]
?_0763: mov esi, dword [eax+ecx*4+0B54H]
    mov dx, word [edi+ebp*4]
    mov bx, word [edi+esi*4]
    cmp dx, bx
    jc ?_0765
    jnz ?_0764
    mov dl, byte [eax+ebp+1450H]
    mov bl, byte [esi+eax+1450H]
    cmp dl, bl
    jbe ?_0766
?_0764: mov edx, dword [esp+1CH]
    mov dword [esp+1CH], ecx
    shl ecx, 1
    mov dword [eax+edx*4+0B54H], esi
    mov edx, dword [eax+1448H]
    cmp ecx, edx
    jle ?_0760
?_0765: mov ecx, dword [esp+1CH]
    pop edi
    pop esi
    mov dword [eax+ecx*4+0B54H], ebp
    pop ebp
    pop ebx
    ret
?_0766: mov edx, dword [esp+1CH]
    pop edi
    pop esi
    mov dword [eax+edx*4+0B54H], ebp
    pop ebp
    pop ebx
    ret
