; ---- 1001047D ----
?_1883:
    mov esi, dword [esi+16CH]
    push esi
    mov ecx, dword [esi+65H]
    push ecx
    push eax
    call ?_1293
    add esp, 12
    xor eax, eax
    pop edi
    pop esi
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_1884: mov edx, dword [esp+4H]
    xor ecx, ecx
    push ebx
    push esi
    mov cl, byte [edx]
    mov esi, dword [?_5668]
    add esi, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    mov ecx, dword [edx+65H]
    mov dl, 1
    lea eax, [eax+eax*2]
    lea eax, [esi+eax*4]
    mov al, byte [eax+247H]
    cmp al, dl
    jnz ?_1885
    mov bl, byte [ecx+19H]
    mov eax, 8
    cmp bl, dl
    jnz ?_1890
    pop esi
    mov eax, 12
    pop ebx
    ret
?_1885: cmp al, 2
    jnz ?_1887
    mov bl, byte [ecx+19H]
    mov eax, 12
    cmp bl, dl
    jnz ?_1886
    mov eax, 18
?_1886: cmp byte [ecx+1AH], dl
    jnz ?_1890
    pop esi
    add eax, 2
    pop ebx
    ret
?_1887: mov bl, byte [ecx+19H]
    mov eax, 16
    cmp bl, dl
    jnz ?_1888
    mov eax, 24
?_1888: cmp byte [ecx+1AH], dl
    jnz ?_1889
    add eax, 4
?_1889: cmp byte [ecx+1BH], dl
    jnz ?_1890
    add eax, 2
?_1890: pop esi
    pop ebx
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_1891: mov eax, dword [esp+8H]
    test eax, eax
    jnz ?_1893
    mov eax, dword [esp+4H]
    mov ecx, dword [eax+8H]
    test ecx, ecx
    jz ?_1892
    mov cl, byte [eax+18H]
    test cl, cl
    jnz ?_1899
?_1892: xor eax, eax
    ret
?_1893: cmp eax, 1
    jnz ?_1895
    mov eax, dword [esp+4H]
    mov ecx, dword [eax+0CH]
    test ecx, ecx
    jz ?_1894
    mov cl, byte [eax+19H]
    test cl, cl
    jnz ?_1899
?_1894: xor eax, eax
    ret
?_1895: cmp eax, 2
    jnz ?_1897
    mov eax, dword [esp+4H]
    mov ecx, dword [eax+10H]
    test ecx, ecx
    jz ?_1896
    mov cl, byte [eax+1AH]
    test cl, cl
    jnz ?_1899
?_1896: xor eax, eax
    ret
?_1897: cmp eax, 3
    jnz ?_1899
    mov eax, dword [esp+4H]
    mov ecx, dword [eax+14H]
    test ecx, ecx
    jz ?_1898
    mov cl, byte [eax+1BH]
    test cl, cl
    jnz ?_1899
?_1898: xor eax, eax
    ret
