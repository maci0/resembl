; ---- 10010700 ----
?_1914:
    mov ecx, dword [esp+8H]
    xor eax, eax
    cmp dword [ecx+4H], -1
    sete al
    ret
    nop
    nop
?_1915: push ebx
    push ebp
    mov ebp, dword [esp+10H]
    xor ecx, ecx
    mov edx, dword [?_5668]
    mov ebx, dword [esp+1CH]
    mov cl, byte [ebp]
    push esi
    add edx, ecx
    push edi
    lea eax, [ecx+ecx*2]
    mov edi, dword [ebp+65H]
    shl eax, 4
    add eax, ecx
    cmp ebx, 255
    lea eax, [eax+eax*2]
    lea esi, [edx+eax*4]
    jz ?_1916
    push ebx
    push edi
    call ?_1891
    add esp, 8
    test eax, eax
    je ?_1929
?_1916: test ebx, ebx
    jnz ?_1917
    xor eax, eax
    mov edx, dword [edi+8H]
    mov al, byte [esi+247H]
    mov eax, dword [?_4929+eax*4]
    lea ecx, [eax+eax*4]
    lea ebp, [edx+ecx*4]
    jmp ?_1921
?_1917: cmp ebx, 1
    jnz ?_1918
    xor eax, eax
    mov edx, dword [edi+0CH]
    mov al, byte [esi+247H]
    mov eax, dword [?_4930+eax*4]
    lea ecx, [eax+eax*4]
    lea ebp, [edx+ecx*4]
    jmp ?_1921
?_1918: cmp ebx, 2
    jnz ?_1919
    xor eax, eax
    mov edx, dword [edi+10H]
    mov al, byte [esi+247H]
    mov eax, dword [?_4931+eax*4]
    lea ecx, [eax+eax*4]
    lea ebp, [edx+ecx*4]
    jmp ?_1921
?_1919: cmp ebx, 3
    jnz ?_1920
    xor eax, eax
    mov edx, dword [edi+14H]
    mov al, byte [esi+247H]
    mov eax, dword [?_4932+eax*4]
    lea ecx, [eax+eax*4]
    lea ebp, [edx+ecx*4]
    jmp ?_1921
?_1920: cmp ebx, 255
    jnz ?_1929
    push ebp
    call ?_1884
    mov ecx, dword [edi+1CH]
    lea eax, [eax+eax*4]
    add esp, 4
    lea ebp, [ecx+eax*4]
?_1921: mov esi, dword [esp+1CH]
    test esi, esi
    jnz ?_1926
    test ebx, ebx
    jnz ?_1922
    mov esi, dword [edi+8H]
    jmp ?_1927
?_1922: cmp ebx, 1
    jnz ?_1923
    mov esi, dword [edi+0CH]
    jmp ?_1927
?_1923: cmp ebx, 2
    jnz ?_1924
    mov esi, dword [edi+10H]
    jmp ?_1927
?_1924: cmp ebx, 3
    jnz ?_1925
    mov esi, dword [edi+14H]
    jmp ?_1927
?_1925: mov esi, dword [edi+1CH]
    jmp ?_1927
?_1926: add esi, 20
?_1927: cmp esi, ebp
    jnc ?_1929
    mov edi, dword [esp+20H]
    mov ebx, dword [esp+14H]
?_1928: test edi, edi
    jz ?_1930
    push esi
    push ebx
    call edi
    add esp, 8
    test eax, eax
    jnz ?_1930
    add esi, 20
    cmp esi, ebp
    jc ?_1928
?_1929: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    ret
